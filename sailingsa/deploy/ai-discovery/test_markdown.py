import tempfile
from pathlib import Path
import unittest
import markdown_server as m

class MarkdownTests(unittest.TestCase):
    def test_render(self):
        body = b'''<html><head><title>Event - SailingSA</title></head>
        <body><nav>Home</nav><div class="regatta-page"><h1>Regatta Results</h1>
        <p>Final results</p><table><tr><th>Rank</th><th>Helm</th><th>R1</th></tr>
        <tr><td>1</td><td><a href="/sailor/example">Example</a></td><td>1</td></tr></table>
        <div style="display:none">PRIVATE</div><script>PRIVATE_JS</script><form>SECRET</form>
        <a href="/admin/dashboard">Admin page</a></div></body></html>'''
        s=m.convert(body, m.SITE+'/regatta/example').decode()
        self.assertIn('# Regatta Results', s)
        self.assertIn('| Rank | Helm | R1 |', s)
        self.assertIn('| 1 | [Example](https://sailingsa.co.za/sailor/example) | 1 |', s)
        self.assertNotIn('PRIVATE', s); self.assertNotIn('SECRET',s)
        self.assertNotIn('/admin/dashboard',s)
    def test_gated(self):
        s=m.convert(b'<html><head><title>Class</title><meta name="description" content="Public summary"></head><body><main></main><div role="dialog">Secret</div></body></html>',m.SITE+'/class/example').decode()
        self.assertIn('Public summary',s); self.assertIn('sign-in',s); self.assertNotIn('Secret',s)
    def test_paths(self):
        for p in ('/', '/events', '/guides/a/'):
            self.assertEqual(m.source_path(m.md_path(p)),p)
        for p in ('/admin/foo', '/api/a', '/auth/x', '/dev1/', '/regatta/../admin'):
            self.assertFalse(m.allowed_path(p))
        self.assertIsNone(m.canonical_path('https://example.org/events'))
        self.assertIsNone(m.canonical_path(m.SITE+'/events?private=1'))
    def test_sitemap_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            m.WEBROOT=Path(d);m.INDEX={};m.INDEX_TIME=0
            (m.WEBROOT/'sitemap.xml').write_text('<sitemapindex><sitemap><loc>'+m.SITE+'/sitemap-core.xml</loc></sitemap></sitemapindex>')
            urls=['/']+['/regatta/example-'+str(i) for i in range(10)]+['/regatta/example-1','/admin/dashboard']
            (m.WEBROOT/'sitemap-core.xml').write_text('<urlset>'+''.join('<url><loc>'+m.SITE+u+'</loc></url>' for u in urls)+'</urlset>')
            self.assertEqual(len(m.sitemap_index()),11)

if __name__=='__main__':
    unittest.main()
