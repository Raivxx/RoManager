import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ram import importer  # noqa: E402

C1 = "_|WARNING:-DO-NOT-SHARE-THIS.--Sharing-this-will-allow-someone-to-log-in-as-you.|_" + "AB12" * 40
C2 = "_|WARNING:-DO-NOT-SHARE-THIS.--Sharing-this-will-allow-someone-to-log-in-as-you.|_" + "CD34" * 40
C3 = "_|WARNING:-DO-NOT-SHARE-THIS.--Sharing-this-will-allow-someone-to-log-in-as-you.|_" + "EF56" * 40


def write(d, name, text):
    with open(os.path.join(d, name), "w", encoding="utf-8") as f:
        f.write(text)


class Importer(unittest.TestCase):
    def test_formats(self):
        f = importer.find_cookies
        self.assertEqual(f(C1), [C1])
        self.assertEqual(f(f"name:pw:{C1}"), [C1])
        self.assertEqual(f(C1.replace("|", "%7C")), [C1])
        self.assertEqual(f(f"roblox.com\tTRUE\t/\tTRUE\t0\t.ROBLOSECURITY\t{C1}"), [C1])
        self.assertEqual(f(f"{C1}\n{C2}\n{C1}"), [C1, C2])
        self.assertEqual(f("hallo welt"), [])

    def test_folder_with_accounts_json(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "u3966620283.cookie", C1)
            write(d, "u11582377008.cookie", C2 + "\n")
            write(d, "accounts.json", json.dumps([
                {"UserId": 3966620283, "Username": "Alpha", "Group": "Main", "Description": "mein Main"},
                {"id": 11582377008, "name": "Beta"}]))
            r = importer.parse_paths([d])
            self.assertEqual(r["files"], 3)
            by = {e["user_id"]: e for e in r["entries"]}
            self.assertEqual(by[3966620283]["username"], "Alpha")
            self.assertEqual(by[3966620283]["group"], "Main")
            self.assertEqual(by[3966620283]["notes"], "mein Main")
            self.assertEqual(by[11582377008]["username"], "Beta")

    def test_json_with_cookies_and_dedupe(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "accounts.json", json.dumps({"accounts": [{"Username": "X", "UserId": 5555555, "Cookie": C3, "Group": "G"}]}))
            write(d, "u5555555.cookie", C3)
            write(d, "list.txt", f"{C1}\n{C2}\n")
            r = importer.parse_paths([d])
            self.assertEqual(len(r["entries"]), 3)
            x = next(e for e in r["entries"] if e["cookie"] == C3)
            self.assertEqual((x["username"], x["group"], x["user_id"]), ("X", "G", 5555555))

    def test_single_files_and_skip(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "u12345678.cookie", f'{{"name": ".ROBLOSECURITY", "value": "{C1}"}}')
            r = importer.parse_paths([os.path.join(d, "u12345678.cookie"), os.path.join(d, "fehlt.cookie")])
            self.assertEqual(len(r["entries"]), 1)
            self.assertEqual(r["files"], 1)
            self.assertEqual(r["entries"][0]["user_id"], 12345678)
            self.assertNotIn("username", r["entries"][0])


class Encodings(unittest.TestCase):
    def _files(self, d, **named):
        for n, b in named.items():
            with open(os.path.join(d, n), "wb") as f:
                f.write(b)

    def test_utf16_base64_hex(self):
        import base64
        with tempfile.TemporaryDirectory() as d:
            self._files(d, **{
                "u11111111.cookie": C1.encode("utf-16"),                       # UTF-16 mit BOM
                "u22222222.cookie": C2.encode("utf-16-le"),                    # UTF-16 ohne BOM
                "u33333333.cookie": base64.b64encode(C3.encode()),             # Base64
                "u44444444.cookie": ("_|WARNING:-DO-NOT-SHARE-THIS.|_" + "AB" * 60).encode().hex().encode(),  # Hex
            })
            r = importer.parse_paths([d])
            by = {e["user_id"]: e["cookie"] for e in r["entries"]}
            self.assertEqual(by[11111111], C1)
            self.assertEqual(by[22222222], C2)
            self.assertEqual(by[33333333], C3)
            self.assertTrue(by[44444444].startswith("_|WARNING"))
            self.assertEqual(r["unknown"], [])

    def test_url_is_not_a_cookie(self):
        with tempfile.TemporaryDirectory() as d:
            url = "https://tr.rbxcdn.com/" + "a1b2c3" * 30 + "/150/150/AvatarHeadshot/Png/noFilter"
            write(d, "accounts.json", json.dumps([{"UserId": 5555555, "Username": "A", "Avatar": url, "Path": "C:\\x\\" + "y" * 120}]))
            r = importer.parse_paths([d])
            self.assertEqual(r["entries"], [])

    def test_unknown_file_diagnostic(self):
        with tempfile.TemporaryDirectory() as d:
            self._files(d, **{"u12345678.cookie": bytes(range(1, 200)) * 5})
            r = importer.parse_paths([d])
            self.assertEqual(r["entries"], [])
            self.assertEqual(len(r["unknown"]), 1)
            self.assertIn("Bytes", r["unknown"][0])
            self.assertNotIn("WARNING", r["unknown"][0])


class Dpapi(unittest.TestCase):
    def test_header_detected(self):
        blob = importer.DPAPI_HEADER + b"\x01\x15\xd1\x11" + bytes(range(256)) * 5
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "u3966620283.cookie"), "wb") as f:
                f.write(blob)
            r = importer.parse_paths([d], ["geheim"])
            self.assertEqual(r["entries"], [])
            self.assertIn("DPAPI", r["unknown"][0])

    def test_entropy_variants(self):
        v = importer.entropy_variants(["abc", ""])
        self.assertEqual(v[:3], [None, b"abc", "abc".encode("utf-16-le")])


if __name__ == "__main__":
    unittest.main()
