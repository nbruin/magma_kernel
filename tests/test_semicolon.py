import unittest

from magmakernel.session import terminated_code


class SemicolonTest(unittest.TestCase):
    def test_final_non_whitespace_character(self):
        for code, expected in [
            ("", ""),
            (" \n\t", " \n\t"),
            ("a", "a;"),
            ("a \n", "a; \n"),
            ("a; \n", "a; \n"),
            ("a; // comment", "a; // comment;"),
        ]:
            with self.subTest(code=code):
                self.assertEqual(terminated_code(code), expected)

    def test_large_already_terminated_cell_is_reused(self):
        code = 's := "' + "x" * 5_000_000 + '";'
        self.assertIs(terminated_code(code), code)
