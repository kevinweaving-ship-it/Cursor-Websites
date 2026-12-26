"""Results print/PDF: A4 landscape, event header only, sponsors at the foot, clickable."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class TestRegattaResultsPdfLandscape(unittest.TestCase):
    def test_print_css_is_landscape_and_hides_ssa_header(self):
        from sailingsa.backend.regatta_print_compact_css import (
            PRINT_COMPACT_CSS,
            PRINT_DOCUMENT_CSS,
            print_share_bar_html,
        )

        self.assertIn("@page { size: A4 landscape", PRINT_COMPACT_CSS)
        self.assertNotIn("@page { size: A4 portrait", PRINT_COMPACT_CSS)
        self.assertIn("@page { size: A4 landscape", PRINT_DOCUMENT_CSS)
        self.assertIn(".site-header", PRINT_COMPACT_CSS)
        self.assertIn(".admin-v10-second-header", PRINT_COMPACT_CSS)
        self.assertIn(".regatta-sponsors", PRINT_COMPACT_CSS)
        self.assertIn("html.ssa-print-landscape th, html.ssa-print-landscape td", PRINT_DOCUMENT_CSS)
        self.assertIn("table-layout: auto", PRINT_DOCUMENT_CSS)
        self.assertNotIn("table-layout: fixed", PRINT_DOCUMENT_CSS)
        self.assertIn("font-size: 8pt", PRINT_DOCUMENT_CSS)
        self.assertIn("max-height: 40px", PRINT_DOCUMENT_CSS)
        self.assertIn("#midmar-leaderboard", PRINT_DOCUMENT_CSS)
        self.assertIn("#ssa-live-roundup-link", PRINT_DOCUMENT_CSS)
        self.assertIn("tsc-cape-classic", print_share_bar_html())
        html = print_share_bar_html()
        self.assertIn("A4 landscape", html)
        self.assertIn("ssa-print-landscape", html)
        self.assertIn("ssaPdfDownload", html)
        self.assertIn("ssaPdfPrint", html)

    def test_parent_mirror_has_event_header_sponsors_and_no_site_header(self):
        from sailingsa.backend.regatta_pdf_public_sheet import (
            build_parent_mirror_document,
            extract_parent_sponsors_html,
        )

        sponsors = (
            '<section class="regatta-sponsors" aria-label="Event sponsors">'
            '<a href="/sponsors/sail-africa"><img src="/artwork/Sponsor Logo/x.png" alt="Sail Africa"></a>'
            "</section>"
        )
        html = build_parent_mirror_document(
            header_html='<div class="regatta-header-wrap"><div class="header">'
            '<div class="regatta-name"><a href="/regatta/demo">Demo</a></div></div></div>',
            fleets=[{"html": '<div class="fleet-section"><a href="/sailor/1">Ann</a></div>'}],
            orient="landscape",
            event_name="Demo",
            sheet_url="https://sailingsa.co.za/regatta/demo",
            sponsors_html=sponsors,
        )
        self.assertIn("ssa-print-landscape", html)
        self.assertIn("A4 landscape", html)
        self.assertIn("regatta-header-wrap", html)
        self.assertIn("regatta-sponsors", html)
        self.assertIn('href="https://sailingsa.co.za/sailor/1"', html)
        self.assertNotIn('class="site-header"', html)
        from sailingsa.backend.regatta_pdf_public_sheet import _parent_screen_tokens_css

        tokens = _parent_screen_tokens_css("landscape")
        self.assertIn("page-break-inside:auto", tokens)
        self.assertNotIn("page-break-inside:avoid}", tokens.split(".fleet-section", 1)[1].split(".class-header", 1)[0])
        self.assertIn("sail-africa", extract_parent_sponsors_html(sponsors))

    def test_public_export_has_clickable_links_and_no_zoom_fit(self):
        from sailingsa.backend.result_export import document

        page = """
        <html><head><title>Event | SailingSA</title></head><body>
        <header class="site-header">SSA</header>
        <div class="regatta-header-wrap"><div class="header">
          <div class="regatta-name"><a href="/regatta/demo">Demo Nats</a></div>
        </div></div>
        <div class="fleet-section"><table class="fleet-results-table rs-compact-row-logos">
          <tr><td class="helm-col"><a href="/sailor/ann">Ann Helm</a></td>
              <td class="crew-col"><a href="/sailor/bob">Bob Crew</a></td>
              <td class="sail-col"><a href="/boat/mirror-1">70846</a></td>
              <td class="club-col"><a href="/club/tsc">TSC</a></td></tr>
        </table></div>
        <p id="ssa-live-roundup-link">Live Event Special — after 8 races</p>
        <section class="regatta-sponsors"><a href="/sponsors/ziptrak">
          <img src="/artwork/Sponsor Logo/ziptrak.png" alt="Ziptrak"></a></section>
        </body></html>
        """
        html = document(page, "https://sailingsa.co.za/regatta/demo", "demo")
        self.assertIsNotNone(html)
        self.assertIn("ssa-print-landscape", html)
        self.assertIn("A4 landscape", html)
        self.assertIn("Ann Helm", html)
        self.assertIn('href="https://sailingsa.co.za/sailor/ann"', html)
        self.assertIn('href="https://sailingsa.co.za/sailor/bob"', html)
        self.assertIn('href="https://sailingsa.co.za/club/tsc"', html)
        self.assertIn("regatta-sponsors", html)
        self.assertNotIn("style.zoom", html)
        self.assertNotIn("overflow-wrap:anywhere", html)
        self.assertNotIn("Live Event Special", html)
        self.assertNotIn('class="site-header"', html)


if __name__ == "__main__":
    unittest.main()
