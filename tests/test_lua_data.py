import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from lua_data import LuaDataError, load, loads


class LuaDataTests(unittest.TestCase):
    def test_assignments_and_mixed_table(self):
        self.assertEqual(loads('DB = {"a", [4] = "d", name = true, [2] = false, nil, 7}; Other = -1.25e2'),
                         {"DB": {1: "a", 4: "d", "name": True, 3: 7}, "Other": -125.0})

    def test_nested_tables_and_numeric_keys(self):
        self.assertEqual(loads('A = {[100] = {value = 0xFF}, [-3] = .5}'),
                         {"A": {100: {"value": 255}, -3: 0.5}})

    def test_utf8_and_binary_roundtrip(self):
        value = loads(b'DB = "\xc3\xa9\\000\\255\\195\\169"')["DB"]
        self.assertEqual(value.encode("utf-8", "surrogateescape"), b"\xc3\xa9\0\xff\xc3\xa9")
        self.assertEqual(loads('DB = "Éléonore"')["DB"], "Éléonore")

    def test_quoted_escape_forms(self):
        self.assertEqual(loads(r'''A = "\a\b\f\n\r\t\v\\\"\'\x41\0123"''')["A"],
                         '\a\b\f\n\r\t\v\\"\'A\f3')
        self.assertEqual(loads(b'A = "a\\\r\nb\\z \n\tc"')["A"], "a\nbc")

    def test_long_strings_and_comments(self):
        self.assertEqual(loads('-- hi\r\n--[=[ ignored ]==] ]=]\nA = [==[\r\nx\r\ny ]=]z]==] --end'),
                         {"A": "x\ny ]=]z"})
        self.assertEqual(loads('A = { [[one]], [=[two]=] }'), {"A": {1: "one", 2: "two"}})

    def test_nil_removes_table_key_but_preserves_array_index(self):
        self.assertEqual(loads('A = { [1] = 3, [1] = nil, nil, "second" }; B=nil'),
                         {"A": {2: "second"}, "B": None})

    def test_rejects_executable_and_malformed_lua(self):
        cases = ['os.execute("bad")', 'A = dofile("bad")', 'A = function() end',
                 'A = 1 + 2', 'A = {x = 1} print("bad")', 'A = foo',
                 'local A = 1', 'return {}', 'A = {true = 1}', 'A = {[true] = 1}',
                 'A = {[nil] = 1}', 'A = {function = 1}', 'while = 1', 'A = {1 2}', 'A = "\\999"', 'A = "\\q"',
                 'A = "\\xG0"', 'A = "unterminated', 'A = [[unterminated',
                 'A = {', 'A = 1e999', 'A = "raw\nnewline"', 'A = 1; --[[oops', 'A = ' + '9' * 257]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(LuaDataError):
                loads(case)

    def test_limits(self):
        for data, limits in [('A = 1', {"max_bytes": 3}),
                             ('A = {{{1}}}', {"max_depth": 2}),
                             ('A = {1,2,3}', {"max_nodes": 3}),
                             ('A = "abcd"', {"max_string_bytes": 3}),
                             ('A = [[abcd]]', {"max_string_bytes": 3})]:
            with self.subTest(limits=limits), self.assertRaises(LuaDataError):
                loads(data, **limits)

    def test_file_reader(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.lua"
            path.write_bytes(b"A = { 42 }")
            self.assertEqual(load(path), {"A": {1: 42}})
            with self.assertRaises(LuaDataError):
                load(path, max_bytes=3)
            self.assertEqual(path.read_bytes(), b"A = { 42 }")

    def test_error_does_not_echo_data(self):
        with self.assertRaises(LuaDataError) as error:
            loads('SecretName = "private" + 1')
        self.assertNotIn("private", str(error.exception))
        self.assertNotIn("SecretName", str(error.exception))


if __name__ == "__main__":
    unittest.main()
