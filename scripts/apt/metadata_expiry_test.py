# SPDX-License-Identifier: MIT
"""Offline deadline, identity and alert regressions."""
from email.utils import formatdate
import unittest
from unittest.mock import patch

import metadata_expiry as m


START = 1800000000
END = START + 180 * 86400


def message(suite='bookworm', expiry=END):
    return (f'Origin: WsprryPi\nLabel: WsprryPi\nSuite: {suite}\nCodename: {suite}\n'
            f'Date: {formatdate(START, usegmt=True)}\nValid-Until: {formatdate(expiry, usegmt=True)}\n'
            'SHA256:\n index\n').encode()


class Metadata(unittest.TestCase):
    def test_boundaries(self):
        for suite in m.SUITES:
            for days, before in ((30, None), (14, 30), (7, 14)):
                instant = END - days * 86400
                for offset, expected in ((-1, before), (0, days), (1, days)):
                    self.assertEqual(m.assess(message(suite), suite, instant + offset)[0], expected)
            self.assertEqual(m.assess(message(suite), suite, END - 1)[0], 7)

    def test_invalid_intervals(self):
        for expiry, now in ((END, END), (END, END+1), (END, START-1), (END+1, START), (START, START)):
            with self.assertRaises(ValueError):
                m.assess(message(expiry=expiry), 'bookworm', now)

    def test_wrong_or_ambiguous_header(self):
        for data in (message('trixie'), message().replace(b'WsprryPi', b'Other'),
                     message().replace(b'Date:', b'date: duplicate\nDate:'),
                     message().replace(b'GMT', b''), message().replace(b'Valid-Until:', b'Unknown:')):
            with self.assertRaises((ValueError, KeyError)):
                m.assess(data, 'bookworm', START)

    def test_unsigned(self):
        with self.assertRaises(ValueError):
            m.authenticate(message())

    def test_both_suites_and_failure_priority(self):
        with patch.object(m, 'fetch') as fetch, patch.object(m, 'authenticate', lambda data: data), \
                patch.object(m.time, 'time', return_value=START), patch('builtins.print') as output:
            for first, second, status in ((message(), message('trixie'), 0),
                                          (message(expiry=START+86400), message('trixie'), 1),
                                          (OSError(), message('trixie', START+86400), 2),
                                          (message(), message('trixie', START), 2)):
                fetch.side_effect = [first, second]
                self.assertEqual(m.main(), status)
                self.assertEqual(output.call_count, 2)
                output.reset_mock()


if __name__ == '__main__':
    unittest.main()
