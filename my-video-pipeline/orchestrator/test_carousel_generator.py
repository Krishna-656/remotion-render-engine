import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from orchestrator.carousel_generator import (
    SLIDE_HEIGHT,
    SLIDE_WIDTH,
    generate_carousel_plan,
    render_carousel_slides,
)


class CarouselGeneratorTests(unittest.TestCase):
    def test_fallback_carousel_plan_supports_english_and_telugish(self) -> None:
        eng = generate_carousel_plan("Phone Battery Optimization", language="english", api_keys=[])
        tel = generate_carousel_plan("Phone Battery Optimization", language="telugish", api_keys=[])

        for plan in (eng, tel):
            slides = plan["slides"]
            self.assertEqual(len(slides), 8)
            self.assertEqual(slides[0]["mode"], "photo")
            self.assertEqual(slides[1]["mode"], "note")
            self.assertEqual(slides[2]["mode"], "photo")
            self.assertEqual(slides[3]["mode"], "note")
            self.assertEqual(slides[6]["mode"], "photo")
            self.assertEqual(slides[7]["mode"], "photo")
            self.assertTrue(plan["caption"])

    def test_render_carousel_slides_writes_8_4x5_jpegs_and_caption(self) -> None:
        plan = generate_carousel_plan("USB-C Cable Speeds", language="english", api_keys=[])
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "carousel"
            with patch("orchestrator.carousel_generator._fetch_pexels_photo", return_value=None):
                paths = render_carousel_slides(plan, out_dir, pexels_keys=[])

            self.assertEqual(len(paths), 8)
            for p in paths:
                self.assertTrue(p.is_file())
                with Image.open(p) as img:
                    self.assertEqual(img.size, (SLIDE_WIDTH, SLIDE_HEIGHT))
            self.assertTrue((out_dir / "caption.txt").is_file())
            self.assertTrue((out_dir / "carousel_plan.json").is_file())


if __name__ == "__main__":
    unittest.main()
