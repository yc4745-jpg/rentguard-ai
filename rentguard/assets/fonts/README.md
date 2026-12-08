# PDF fallback fonts

- `DejaVuSans.ttf`: copied from the bundled Poppler runtime; DejaVu/Bitstream license in `DejaVu-LICENSE.txt`. Upstream: https://github.com/dejavu-fonts/dejavu-fonts
- `NotoSansBengali-Regular.ttf`: upstream https://github.com/notofonts/noto-fonts/tree/main/hinted/ttf/NotoSansBengali; SIL Open Font License in `Noto-LICENSE.txt`.
- `NotoSansArabic-Regular.ttf`: copied from the bundled LibreOffice runtime; upstream https://github.com/notofonts/noto-fonts/tree/main/hinted/ttf/NotoSansArabic; SIL Open Font License in `Noto-LICENSE.txt`.

The main Vera fonts ship with ReportLab. Chinese and Korean use ReportLab's predefined Unicode CID font mappings. No fonts are fetched during report generation.
