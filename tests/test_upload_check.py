from pathlib import Path
import asyncio

import pytest

from rentguard.documents import DocumentFile, DocumentParseError, parse_documents
from rentguard.investigation import InvestigationDependencies, run_investigation
from rentguard.retrieval import HashEmbeddingProvider
from rentguard.schemas import InvestigationRequest
from rentguard.upload_check import UploadContentError, check_upload_content


LEASE = b"Residential lease agreement. Landlord lets the premises to Tenant. Monthly rent $2000. Lease term 12 months."
RIDER = b"Pet addendum to the residential lease. Tenant pays a pet fee."
RESUME = b"Professional experience: Rental property manager. Education and skills. Resume."


@pytest.mark.parametrize("text", [
    RESUME,
    b"Credit card statement. Account balance $2000. Transactions and payment due.",
    b"A study of lease agreements. Abstract: rental market analysis. Methodology and references.",
    b"Recipe: combine flour, eggs, and sugar. Bake for 30 minutes.",
    b"Vehicle lease agreement. Monthly rent $500. Lessee and lessor agree.",
    b"Bonjour. Ceci est un document que le controle ne peut pas identifier.",
])
def test_rejects_unrelated_or_unidentified_content_even_with_lease_filename(text):
    with pytest.raises(UploadContentError, match="No model review was started"):
        check_upload_content(parse_documents([DocumentFile("lease.txt", text)]))


def test_mixed_upload_identifies_bad_file_instead_of_silently_skipping_it():
    with pytest.raises(UploadContentError) as captured:
        check_upload_content(parse_documents([
            DocumentFile("contract.txt", LEASE), DocumentFile("resume.txt", RESUME),
        ]))
    assert "resume.txt" in str(captured.value)
    assert "Remove or replace" in str(captured.value)


def test_accepts_main_lease_after_addendum_without_relying_on_upload_order():
    result = check_upload_content(parse_documents([
        DocumentFile("pets.txt", RIDER), DocumentFile("document.txt", LEASE),
    ]))
    assert result.lease_files == ("document.txt",)
    assert result.supporting_files == ("pets.txt",)
    assert not result.limited


def test_related_attachment_does_not_need_rent_amount():
    result = check_upload_content(parse_documents([DocumentFile("pets.txt", RIDER)]))
    assert result.limited


def test_notice_clause_inside_main_lease_does_not_make_it_attachment_only():
    result = check_upload_content(parse_documents([DocumentFile(
        "contract.txt", LEASE + b" Tenant shall give written notice before termination."
    )]))
    assert not result.limited


def test_non_ny_property_skips_nyc_hpd_and_flags_referenced_riders():
    from rentguard.schemas import AddressInput, LeaseProfile

    document = DocumentFile("lease.txt", (
        b"Residential lease agreement. Landlord and Tenant agree.\n"
        b"CITY/STATE/ZIP: SAMPLE CITY / NJ / 07000\n"
        b"MONTHLY RENT: $2,000.00\nTERM: 12 months\n"
        b"41. ATTACHMENTS: Move Out Charges rider.\n"
    ))
    check = check_upload_content(parse_documents([document]))
    assert check.property_state == "NJ"
    assert check.references_attachments

    class Extraction:
        async def extract(self, evidence):
            return LeaseProfile(
                rent=2000, term_months=12, evidence_ids=[item.id for item in evidence],
                rent_evidence_ids=[evidence[2].id],
            )

    def fail_hpd(_address):
        pytest.fail("NYC HPD must not be queried for an NJ property")

    async def model(*_args):
        return {"findings": []}

    deps = InvestigationDependencies(
        extraction_provider=Extraction(), embedding_provider=HashEmbeddingProvider(),
        investigator_model=model, critic_model=model, live_hpd_lookup=fail_hpd,
    )
    report = asyncio.run(run_investigation(
        InvestigationRequest(address=AddressInput(
            house_number="10", street="SAMPLE STREET", borough="QUEENS", zip_code="11103",
        ), mode="live"), [document], dependencies=deps, use_critic=False,
    ))
    assert report.building.status.value == "unavailable"
    assert any("outside New York" in question for question in report.questions)
    assert any("attachments or riders" in question for question in report.questions)
    assert any("HPD lookup skipped" in (event.detail or "") for event in report.audit_events)


def test_attachment_only_pipeline_remains_partial_even_if_model_returns_complete_costs():
    from rentguard.schemas import LeaseProfile, AddressInput

    class Extraction:
        async def extract(self, evidence):
            return LeaseProfile(
                rent=2000, term_months=12, fixed_monthly_throughout_term=True,
                rent_due_at_move_in=True, evidence_ids=[item.id for item in evidence],
                rent_evidence_ids=[evidence[0].id],
            )

    async def model(*_args):
        return {"findings": []}

    deps = InvestigationDependencies(
        extraction_provider=Extraction(), embedding_provider=HashEmbeddingProvider(),
        investigator_model=model, critic_model=model,
    )
    report = asyncio.run(run_investigation(
        InvestigationRequest(address=AddressInput(
            house_number="30-70", street="34 STREET", borough="QUEENS", zip_code="11103",
        )), [DocumentFile("pets.txt", RIDER)], dependencies=deps, use_critic=False,
    ))
    assert report.status.value == "partial"
    assert "complete main lease" in report.questions[0]
    assert any(event.tool == "check_upload" and event.status == "limited"
               for event in report.audit_events)


def test_duplicate_content_rejected_even_with_different_filenames():
    with pytest.raises(DocumentParseError, match="uploaded more than once"):
        parse_documents([
            DocumentFile("contract.txt", LEASE), DocumentFile("copy.txt", LEASE),
        ])


def test_rejected_upload_never_reaches_extraction_or_agent():
    class NeverCall:
        async def extract(self, _evidence):
            pytest.fail("Rejected uploads must not call extraction")

        async def __call__(self, *_args):
            pytest.fail("Rejected uploads must not call agents")

    deps = InvestigationDependencies(
        extraction_provider=NeverCall(), embedding_provider=HashEmbeddingProvider(),
        investigator_model=NeverCall(), critic_model=NeverCall(),
    )
    with pytest.raises(UploadContentError):
        asyncio.run(run_investigation(
            InvestigationRequest(), [DocumentFile("lease.txt", RESUME)], dependencies=deps,
        ))


@pytest.mark.parametrize("path", sorted(Path("evals/real_world_inputs").glob("*.pdf")))
def test_known_public_rental_forms_are_not_rejected(path):
    if path.name == "arizona_residential_lease.pdf":
        with pytest.raises(DocumentParseError, match="no extractable text"):
            parse_documents([path])
        return
    result = check_upload_content(parse_documents([path]))
    assert result.lease_files or result.supporting_files
