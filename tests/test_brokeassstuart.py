"""Broke-Ass Stuart roundup parsing, on HTML shaped like the real beehiiv feed
(structure and lines from the Dec 29, 2026 "Best Bay Area Events 12/29-1/11" post)."""
import datetime as dt
import unittest

from ingest import area
from ingest.adapters import brokeassstuart as bas

POST = """
<h2 class="heading" style="text-align:center;"><span style="text-decoration:underline;"><b>This Week's Events 12/29-1/4</b></span></h2>
<p class="paragraph" style="text-align:left;"><span style="text-decoration:underline;"><b>Tuesday 12/29</b></span></p>
<p class="paragraph" style="text-align:left;"><a class="link" href="https://brokeassstuart.dothebay.com/events/2026/12/29/the-klezmatics-tickets?utm_source=brokeassstuart.com" target="_blank"><b>The Klezmatics</b></a><br><b>12/29 &amp; 12/30 | The Freight | 2020 Addison St, Berkeley | 8 p.m. | $39-$44</b></p>
<p class="paragraph" style="text-align:left;">Klezmer legends ring in the new year.</p>
<p class="paragraph" style="text-align:left;"><a class="link" href="https://brokeassstuart.dothebay.com/events/2026/12/30/greg-proops-tickets"><b>Greg Proops Live Album Recording</b></a><br><b>12/30 &amp; 12/31 | Punch Line | 444 Battery St, SF | 6:30 &amp; 8:45 p.m. | $41.50+</b></p>
<p class="paragraph" style="text-align:left;">The Smartest Man in the World records a new album.</p>
<p class="paragraph" style="text-align:left;" id="sunrise"><a class="link" href="https://brokeassstuart.dothebay.com/events/2027/1/1/sunrise-street-fest"><b>Sunrise Street Fest</b></a><br><b>1/1 | 11th St | 11th between Folsom &amp; Harrison, SF | 6 a.m. | Free</b></p>
<h2 class="heading"><b>Next Week's Events 1/5-1/11</b></h2>
<p class="paragraph" style="text-align:left;"><a class="link" href="https://brokeassstuart.dothebay.com/events/2027/1/9/some-show"><b>A Long Run Exhibit</b></a><br><b>1/9-3/7 | Some Gallery | 1 Main St, SF | 11 a.m. | Free</b></p>
<p class="paragraph">A <a href="https://example.com">link in a blurb</a> is not an event.</p>
"""


class BrokeAssStuartTest(unittest.TestCase):
    def setUp(self):
        self.evs = bas.parse_roundup(POST, "https://brokeassstuart.com/p/x", dt.date(2026, 12, 29))

    def test_listings(self):
        titles = [e.title for e in self.evs]
        self.assertEqual(titles, ["The Klezmatics", "The Klezmatics", "Greg Proops Live Album Recording",
                                  "Greg Proops Live Album Recording", "Sunrise Street Fest", "A Long Run Exhibit"])

    def test_fields(self):
        proops = self.evs[2]
        self.assertEqual(proops.start, "2026-12-30T18:30-08:00")    # first show, not the 8:45
        self.assertEqual(self.evs[3].start[:10], "2026-12-31")
        self.assertEqual((proops.venue, proops.city, proops.price), ("Punch Line", "SF", "$41.50+"))
        self.assertEqual(proops.source_url, "https://brokeassstuart.dothebay.com/events/2026/12/30/greg-proops-tickets")
        self.assertIn("Smartest Man", proops.description)
        sun = self.evs[4]
        self.assertEqual((sun.start, sun.price), ("2027-01-01T06:00-08:00", "free"))   # January is next year
        run = self.evs[5]
        self.assertEqual((run.start[:10], run.end[:10]), ("2027-01-09", "2027-03-07"))

    def test_area(self):
        self.assertFalse(area.in_area(self.evs[0].to_dict()))      # Berkeley
        self.assertTrue(area.in_area(self.evs[2].to_dict()))       # SF

    def test_clock(self):
        self.assertEqual(bas.parse_clock("10 a.m.-2 p.m."), (10, 0))
        self.assertEqual(bas.parse_clock("7:45 p.m."), (19, 45))
        self.assertEqual(bas.parse_clock("noon"), (12, 0))
        self.assertIsNone(bas.parse_clock("doors TBA"))


if __name__ == "__main__":
    unittest.main()
