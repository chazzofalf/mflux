import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from PIL import Image

import mflux_studio.cli as cli
from mflux_studio.styles import STYLES, build_prompt, get_style, style_names


class _FakeResult:
    returncode = 0


class TestStyles(unittest.TestCase):
    EXPECTED = {
        "anime", "grayscale_photo", "illustration", "line_art",
        "photo", "pixar", "simpsons", "sketch",
    }

    def test_all_expected_styles_present(self):
        self.assertEqual(set(style_names()), self.EXPECTED)
        self.assertEqual(set(STYLES), self.EXPECTED)

    def test_every_style_has_nonempty_fragments(self):
        for name, style in STYLES.items():
            with self.subTest(name=name):
                self.assertTrue(style.positive.strip())
                self.assertTrue(style.negative.strip())
                # Fragments are stored normalized: no leading comma/period.
                self.assertFalse(style.positive.startswith((",", ".")))
                self.assertFalse(style.negative.startswith((",", ".")))

    def test_get_style_unknown_raises_with_valid_names(self):
        with self.assertRaises(ValueError) as ctx:
            get_style("watercolor")
        message = str(ctx.exception)
        self.assertIn("watercolor", message)
        for name in self.EXPECTED:
            self.assertIn(name, message)

    def test_build_prompt_uses_template_and_negative(self):
        style = get_style("pixar")
        prompt, negative = build_prompt(style)
        self.assertTrue(prompt.startswith(
            "Restyle this image in the following style, preserving the "
            "subject, composition, pose, and layout: "))
        self.assertIn("Pixar animation style", prompt)
        self.assertEqual(negative, style.negative)


class TestRunStyle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.input_path = os.path.join(self.tmp.name, "input.png")
        Image.new("RGB", (320, 240), color="red").save(self.input_path)
        self.output_base = os.path.join(self.tmp.name, "out")

    def _base_opts(self, **overrides):
        opts = {
            "mode": "style", "prompt": "", "file": "", "device": "",
            "image_paths": "", "image_path": self.input_path,
            "output": self.output_base, "seed": "42",
            "num_images": "1", "style": "pixar", "resolution": "2x",
        }
        opts.update(overrides)
        return opts

    def _run(self, opts):
        with mock.patch.object(cli, "run_command",
                               return_value=_FakeResult()) as run:
            with redirect_stdout(StringIO()):
                cli.run_style(opts)
        return run

    def test_invokes_edit_model_at_input_size(self):
        run = self._run(self._base_opts())
        self.assertEqual(run.call_count, 1)
        cmd = run.call_args.args[0]
        self.assertEqual(cmd[0], "mflux-generate-qwen-edit")
        self.assertEqual(cmd[cmd.index("--model") + 1],
                         "mflux-community/qwen-image-edit-2511-mflux-bf16")
        self.assertEqual(cmd[cmd.index("--base-model") + 1], "qwen-image-edit")
        self.assertEqual(cmd[cmd.index("--image-paths") + 1], self.input_path)
        self.assertEqual(cmd[cmd.index("--width") + 1], "320")
        self.assertEqual(cmd[cmd.index("--height") + 1], "240")
        self.assertEqual(cmd[cmd.index("--steps") + 1], "40")
        self.assertEqual(cmd[cmd.index("--guidance") + 1], "4")
        self.assertEqual(cmd[cmd.index("--seed") + 1], "42")
        self.assertTrue(cmd[cmd.index("--output") + 1].startswith(self.output_base))
        self.assertTrue(cmd[cmd.index("--output") + 1].endswith(".png"))

    def test_prompt_and_negative_prompt_from_style(self):
        run = self._run(self._base_opts(style="sketch"))
        cmd = run.call_args.args[0]
        prompt, negative = build_prompt(get_style("sketch"))
        self.assertEqual(cmd[cmd.index("--prompt") + 1], prompt)
        self.assertEqual(cmd[cmd.index("--negative-prompt") + 1], negative)

    def test_missing_style_dies(self):
        with self.assertRaises(SystemExit) as ctx, redirect_stdout(StringIO()):
            cli.run_style(self._base_opts(style=""))
        self.assertEqual(ctx.exception.code, 1)

    def test_unknown_style_dies(self):
        with self.assertRaises(SystemExit) as ctx, redirect_stdout(StringIO()):
            cli.run_style(self._base_opts(style="watercolor"))
        self.assertEqual(ctx.exception.code, 1)

    def test_missing_input_image_dies(self):
        with self.assertRaises(SystemExit) as ctx, redirect_stdout(StringIO()):
            cli.run_style(self._base_opts(image_path=os.path.join(self.tmp.name, "nope.png")))
        self.assertEqual(ctx.exception.code, 1)

    def test_seed_conflict_with_multiple_images(self):
        with self.assertRaises(SystemExit) as ctx, redirect_stdout(StringIO()):
            cli.run_style(self._base_opts(num_images="2"))
        self.assertEqual(ctx.exception.code, 1)

    def test_multiple_images_runs_each(self):
        run = self._run(self._base_opts(seed="", num_images="2"))
        self.assertEqual(run.call_count, 2)


class TestStyleRejectedElsewhere(unittest.TestCase):
    def _opts(self, **overrides):
        opts = {
            "mode": "", "prompt": "a fox", "file": "", "device": "",
            "image_paths": "", "image_path": "", "output": "out",
            "seed": "", "num_images": "", "style": "pixar",
            "resolution": "2x",
        }
        opts.update(overrides)
        return opts

    def test_generate_rejects_style(self):
        with self.assertRaises(SystemExit), redirect_stdout(StringIO()):
            cli.run_generate(self._opts(mode="generate"))

    def test_expand_rejects_style(self):
        with self.assertRaises(SystemExit), redirect_stdout(StringIO()):
            cli.run_expand(self._opts(mode="expand", device="ipad"))

    def test_upscale_rejects_style(self):
        with self.assertRaises(SystemExit), redirect_stdout(StringIO()):
            cli.run_upscale(self._opts(mode="upscale", image_path="x.png"))


if __name__ == "__main__":
    unittest.main()
