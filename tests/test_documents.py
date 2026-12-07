from __future__ import annotations

from io import BytesIO
from pathlib import Path
import unittest

from pypdf import PdfReader, PdfWriter

from rentguard.documents import (
    DocumentFile,
    DocumentParseError,
    MAX_FILE_BYTES,
    parse_documents,
)
from rentguard.schemas import Evidence, SourceType


SAMPLES = Path(__file__).resolve().parents[1] / "data" / "samples"


def make_text_pdf(pages: list[str]) -> bytes:
    """Build a tiny valid PDF for parser tests without a PDF-authoring dependency."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    page_ids = []
    for content in pages:
        page_id = len(objects) + 1
        stream_id = page_id + 1
        page_ids.append(page_id)
        escaped = content.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("ascii") if content else b""
        objects.append((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                        f"/Resources << /Font << /F1 3 0 R >> >> /Contents {stream_id} 0 R >>").encode())
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream")
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects[1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()
    result = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(result))
        result.extend(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(result)
    result.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]:
        result.extend(f"{offset:010d} 00000 n \n".encode())
    result.extend((f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
                   f"startxref\n{xref}\n%%EOF\n").encode())
    return bytes(result)


def encrypt_pdf(content: bytes, password: str) -> bytes:
    reader = PdfReader(BytesIO(content))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt(password)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


class DocumentTests(unittest.TestCase):
    def test_txt_keeps_source_and_line_locator(self):
        evidence = parse_documents([SAMPLES / "hidden_fees_lease.txt"])
        self.assertTrue(all(isinstance(item, Evidence) for item in evidence))
        self.assertGreater(len(evidence), 5)
        self.assertEqual(evidence[0].source_name, "hidden_fees_lease.txt")
        self.assertEqual(evidence[0].locator, "line 1")
        rent = next(item for item in evidence if "Base rent" in item.text)
        self.assertEqual(rent.locator, "line 5")
        self.assertIn("$2,800", rent.text)
        self.assertEqual(set(evidence[0].model_dump(mode="json")),
                         {"id", "source_type", "source_name", "locator", "text", "url", "as_of"})
        self.assertEqual(evidence[0].source_type, SourceType.LEASE)

    def test_two_page_pdf_keeps_actual_page_number(self):
        evidence = parse_documents([DocumentFile("lease.pdf", make_text_pdf(["Lease term is 12 months", "Rent is $2800"]))])
        self.assertEqual(len(evidence), 2)
        self.assertEqual(evidence[1].locator, "page 2")
        self.assertIn("Rent is $2800", evidence[1].text)

    def test_same_filename_gets_unique_ids_for_distinct_inputs(self):
        evidence = parse_documents([
            DocumentFile("lease.txt", b"Rent is $2800"),
            DocumentFile("lease.txt", b"Rent is $3000"),
        ])
        self.assertNotEqual(evidence[0].id, evidence[1].id)

    def test_listing_and_addendum_source_types_are_preserved(self):
        evidence = parse_documents([
            DocumentFile("listing.txt", b"No extra fee", SourceType.LISTING),
            DocumentFile("fees.txt", b"Monthly fee: $75", SourceType.ADDENDUM),
        ])
        self.assertEqual([item.source_type for item in evidence],
                         [SourceType.LISTING, SourceType.ADDENDUM])

    def test_rejects_non_document_source_type(self):
        with self.assertRaisesRegex(DocumentParseError, "only lease, listing, or addendum"):
            parse_documents([DocumentFile("policy.txt", b"Policy text", SourceType.POLICY)])

    def test_streamlit_style_getvalue_and_unsafe_name(self):
        class Upload:
            name = r"C:\private\lease.txt"

            def getvalue(self):
                return b"Base rent is $2800"

        evidence = parse_documents([Upload()])
        self.assertEqual(evidence[0].source_name, "lease.txt")

    def test_rejects_scanned_or_corrupt_pdf(self):
        with self.assertRaisesRegex(DocumentParseError, "no extractable text"):
            parse_documents([DocumentFile("scan.pdf", make_text_pdf([""]))])
        with self.assertRaisesRegex(DocumentParseError, "page 2 has no extractable text"):
            parse_documents([DocumentFile("partly-scanned.pdf", make_text_pdf(["Lease text", ""]))])
        with self.assertRaisesRegex(DocumentParseError, "could not be read"):
            parse_documents([DocumentFile("bad.pdf", b"not a pdf")])

    def test_accepts_empty_password_pdf_but_rejects_real_password(self):
        text_pdf = make_text_pdf(["Lease term is 12 months"])
        evidence = parse_documents([
            DocumentFile("agency.pdf", encrypt_pdf(text_pdf, "")),
        ])
        self.assertIn("12 months", evidence[0].text)

        with self.assertRaisesRegex(DocumentParseError, "password-protected"):
            parse_documents([
                DocumentFile("private.pdf", encrypt_pdf(text_pdf, "secret")),
            ])

    def test_rejects_invalid_or_oversized_input(self):
        invalid = [
            (DocumentFile("empty.txt", b""), "empty"),
            (DocumentFile("bad.txt", b"\xff"), "UTF-8"),
            (DocumentFile("bad.docx", b"abc"), "only text PDF and TXT"),
            (DocumentFile("huge.txt", b"x" * (MAX_FILE_BYTES + 1)), "20 MB"),
        ]
        for item, message in invalid:
            with self.subTest(item=item.name), self.assertRaisesRegex(DocumentParseError, message):
                parse_documents([item])

    def test_reading_file_object_preserves_cursor(self):
        class ReadOnlyStream:
            name = "lease.txt"

            def __init__(self):
                self.inner = BytesIO(b"ignore\nRent: $2800")

            def read(self, size):
                return self.inner.read(size)

            def tell(self):
                return self.inner.tell()

            def seek(self, position):
                return self.inner.seek(position)

        stream = ReadOnlyStream()
        stream.seek(7)
        evidence = parse_documents([stream])
        self.assertEqual(stream.tell(), 7)
        self.assertEqual([item.text for item in evidence], ["ignore", "Rent: $2800"])


if __name__ == "__main__":
    unittest.main()
