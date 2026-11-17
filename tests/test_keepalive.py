"""Checks .github/workflows/keepalive.yml against search/account.js and
supabase/schema.sql: the daily ping uses the same project and public key as
the page, never a secret, and calls a function visitors may run. Nothing here
touches the network."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github" / "workflows" / "keepalive.yml").read_text(encoding="utf-8")
ACCOUNT = (ROOT / "search" / "account.js").read_text(encoding="utf-8")
SCHEMA = (ROOT / "supabase" / "schema.sql").read_text(encoding="utf-8")


def page_project():
    url = re.search(r'url:\s*"(https://[a-z0-9]+\.supabase\.co)"', ACCOUNT)
    key = re.search(r'anonKey:\s*"(sb_publishable_[A-Za-z0-9_-]+)"', ACCOUNT)
    return url and url.group(1), key and key.group(1)


class KeepAliveTests(unittest.TestCase):
    def test_same_project_and_public_key_as_the_page(self):
        url, key = page_project()
        self.assertTrue(url and key, "PROJECT in search/account.js")
        self.assertIn("SUPABASE_URL: " + url + "\n", WORKFLOW)
        self.assertIn("SUPABASE_KEY: " + key + "\n", WORKFLOW)

    def test_no_secret_anywhere(self):
        for text, name in ((WORKFLOW, "keepalive.yml"), (ACCOUNT, "account.js")):
            self.assertNotIn("sb_secret_", text, name)
            self.assertNotIn("service_role", text.replace("service or secret key", ""), name)
            self.assertNotIn("secrets.", text, name)

    def test_ping_is_the_one_function_visitors_may_call(self):
        self.assertIn("/rest/v1/rpc/ping", WORKFLOW)
        self.assertIn("create or replace function public.ping()", SCHEMA)
        self.assertIn("grant execute on function public.ping() to anon, authenticated;", SCHEMA)
        anon = re.findall(r"grant [^;]* to [^;]*\banon\b[^;]*;", SCHEMA)
        self.assertEqual(anon, ["grant execute on function public.ping() to anon, authenticated;"])


if __name__ == "__main__":
    unittest.main()
