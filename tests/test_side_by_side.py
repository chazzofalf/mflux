import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import mflux_studio.cli as cli
from mflux_studio.stitch import stitch_side_by_side


class _FakeResult:
    def __init__(self, returncode=0):
        self.returncode = returncode


def _opt(cmd, name):
    """Return the value that follows ``name`` in a command argument list."""
    return cmd[cmd.index(name) + 1]


class TestSideBySide(unittest.TestCase):
    """``--mode side-by-side``: qwen turbo + z-image turbo, stitched."""

    def run_cli(self, argv, run_side_effect=None, stitch_side_effect=None):
        """Run the CLI with ``run_command``/``stitch_side_by_side`` mocked.

        Returns ``(mocked_run, mocked_stitch)``.
        """
        with mock.patch.object(
            cli, "run_command",
            side_effect=run_side_effect,
            return_value=_FakeResult(),
        ) as mocked_run, mock.patch.object(
            cli, "stitch_side_by_side",
            side_effect=stitch_side_effect,
            return_value=(2656, 1328),
        ) as mocked_stitch:
            cli.main(argv)
        return mocked_run, mocked_stitch

    def test_generates_both_halves_with_same_seed(self):
        mocked, _ = self.run_cli([
            "--mode", "side-by-side", "--prompt", "a fox",
            "--output", "fox", "--seed", "42",
        ])
        calls = mocked.call_args_list
        self.assertEqual(len(calls), 2)

        # Left half: qwen-image-2512 with the Lightning turbo LoRA.
        qwen = calls[0].args[0]
        self.assertEqual(qwen[0], "mflux-generate-qwen")
        self.assertEqual(_opt(qwen, "--model"),
                         "mflux-community/qwen-image-2512-mflux-bf16")
        self.assertEqual(_opt(qwen, "--base-model"), "qwen-image")
        self.assertEqual(_opt(qwen, "--steps"), "8")
        self.assertEqual(_opt(qwen, "--guidance"), "1.0")
        self.assertEqual(_opt(qwen, "--lora"), cli.TURBO_LORAS["generate"])

        # Right half: Tongyi-MAI/Z-Image-Turbo, no LoRA.
        zimage = calls[1].args[0]
        self.assertEqual(zimage[0], "mflux-generate-z-image-turbo")
        self.assertEqual(_opt(zimage, "--model"), "Tongyi-MAI/Z-Image-Turbo")
        self.assertEqual(_opt(zimage, "--base-model"), "z-image-turbo")
        self.assertEqual(_opt(zimage, "--steps"), "9")
        self.assertEqual(_opt(zimage, "--guidance"), "0.0")
        self.assertNotIn("--lora", zimage)

        for cmd in (qwen, zimage):
            self.assertEqual(_opt(cmd, "--prompt"), "a fox")
            self.assertEqual(_opt(cmd, "--width"), "1328")
            self.assertEqual(_opt(cmd, "--height"), "1328")
            self.assertEqual(_opt(cmd, "--seed"), "42")

    def test_stitches_halves_and_deletes_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = str(Path(tmp) / "fox")

            def creating_run(cmd):
                Path(_opt(cmd, "--output")).write_bytes(b"")
                return _FakeResult()

            mocked, stitch = self.run_cli(
                ["--mode", "side-by-side", "--prompt", "a fox",
                 "--output", prefix],
                run_side_effect=creating_run,
            )
            qwen_out = _opt(mocked.call_args_list[0].args[0], "--output")
            zimage_out = _opt(mocked.call_args_list[1].args[0], "--output")
            self.assertRegex(qwen_out,
                             rf"^{re.escape(prefix)}_side-by-side_\d{{8}}_\d{{6}}_\d{{1,10}}_qwen\.png$")
            self.assertRegex(zimage_out,
                             rf"^{re.escape(prefix)}_side-by-side_\d{{8}}_\d{{6}}_\d{{1,10}}_z-image-turbo\.png$")

            stitch.assert_called_once()
            stitched = stitch.call_args.args
            self.assertEqual(stitched[0], [qwen_out, zimage_out])
            self.assertRegex(
                stitched[1],
                rf"^{re.escape(prefix)}_side-by-side_\d{{8}}_\d{{6}}_\d{{1,10}}\.png$")
            # The temporary halves are removed after a successful stitch.
            self.assertFalse(Path(qwen_out).exists())
            self.assertFalse(Path(zimage_out).exists())

    def test_num_images_generates_seq_numbered_pairs(self):
        mocked, stitch = self.run_cli([
            "--mode", "side-by-side", "--prompt", "a fox",
            "--output", "fox", "--num_images", "2",
        ])
        self.assertEqual(len(mocked.call_args_list), 4)
        self.assertEqual(stitch.call_count, 2)
        for index, stitch_call in enumerate(stitch.call_args_list, start=1):
            self.assertRegex(
                stitch_call.args[1],
                rf"^fox_side-by-side_{index}_\d{{8}}_\d{{6}}_\d{{1,10}}\.png$")

    def test_prompt_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            prompt_file = Path(tmp) / "prompt.txt"
            prompt_file.write_text("a fox from a file\n\n", encoding="utf-8")
            mocked, _ = self.run_cli([
                "--mode", "side-by-side", "--file", str(prompt_file),
                "--output", "fox",
            ])
            for call in mocked.call_args_list:
                self.assertEqual(_opt(call.args[0], "--prompt"),
                                 "a fox from a file")

    def test_seed_conflict_errors(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_cli([
                "--mode", "side-by-side", "--prompt", "a fox",
                "--output", "fox", "--seed", "42", "--num_images", "2",
            ])
        self.assertEqual(ctx.exception.code, 1)

    def test_missing_prompt_errors(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_cli(["--mode", "side-by-side", "--output", "fox"])
        self.assertEqual(ctx.exception.code, 1)

    def test_missing_output_errors(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_cli(["--mode", "side-by-side", "--prompt", "a fox"])
        self.assertEqual(ctx.exception.code, 1)

    def test_rejects_turbo(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_cli([
                "--mode", "side-by-side", "--prompt", "a fox",
                "--output", "fox", "--turbo",
            ])
        self.assertEqual(ctx.exception.code, 1)

    def test_rejects_zimage(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_cli([
                "--mode", "side-by-side", "--prompt", "a fox",
                "--output", "fox", "--zImage",
            ])
        self.assertEqual(ctx.exception.code, 1)

    def test_rejects_style(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_cli([
                "--mode", "side-by-side", "--prompt", "a fox",
                "--output", "fox", "--style", "pixar",
            ])
        self.assertEqual(ctx.exception.code, 1)

    def test_rejects_non_square_device(self):
        for device in ("ipad", "all"):
            with self.subTest(device=device):
                with self.assertRaises(SystemExit) as ctx:
                    self.run_cli([
                        "--mode", "side-by-side", "--prompt", "a fox",
                        "--output", "fox", "--device", device,
                    ])
                self.assertEqual(ctx.exception.code, 1)

    def test_accepts_square_device(self):
        mocked, _ = self.run_cli([
            "--mode", "side-by-side", "--prompt", "a fox",
            "--output", "fox", "--device", "square",
        ])
        self.assertEqual(len(mocked.call_args_list), 2)

    def test_mode_aliases(self):
        for mode in ("side_by_side", "sbs"):
            with self.subTest(mode=mode):
                mocked, stitch = self.run_cli([
                    "--mode", mode, "--prompt", "a fox", "--output", "fox",
                ])
                self.assertEqual(len(mocked.call_args_list), 2)
                self.assertEqual(stitch.call_count, 1)

    def test_qwen_failure_skips_zimage_and_stitch(self):
        def failing_run(cmd):
            return _FakeResult(1)

        mocked, stitch = self.run_cli(
            ["--mode", "side-by-side", "--prompt", "a fox", "--output", "fox"],
            run_side_effect=failing_run,
        )
        self.assertEqual(len(mocked.call_args_list), 1)
        stitch.assert_not_called()

    def test_zimage_failure_skips_stitch(self):
        outcomes = iter([_FakeResult(0), _FakeResult(1)])

        mocked, stitch = self.run_cli(
            ["--mode", "side-by-side", "--prompt", "a fox", "--output", "fox"],
            run_side_effect=lambda cmd: next(outcomes),
        )
        self.assertEqual(len(mocked.call_args_list), 2)
        stitch.assert_not_called()

    def test_stitch_failure_keeps_halves(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = str(Path(tmp) / "fox")

            def creating_run(cmd):
                Path(_opt(cmd, "--output")).write_bytes(b"")
                return _FakeResult()

            self.run_cli(
                ["--mode", "side-by-side", "--prompt", "a fox",
                 "--output", prefix],
                run_side_effect=creating_run,
                stitch_side_effect=OSError("boom"),
            )
            remaining = sorted(p.name for p in Path(tmp).iterdir())
            self.assertEqual(len(remaining), 2)
            self.assertTrue(any(name.endswith("_qwen.png") for name in remaining))
            self.assertTrue(
                any(name.endswith("_z-image-turbo.png") for name in remaining))


class TestStitchSideBySide(unittest.TestCase):
    """The pure-Pillow stitching helper."""

    def test_joins_images_horizontally(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            left = Path(tmp) / "left.png"
            right = Path(tmp) / "right.png"
            out = Path(tmp) / "stitched.png"
            Image.new("RGB", (2, 3), (255, 0, 0)).save(left)
            Image.new("RGB", (4, 1), (0, 0, 255)).save(right)

            self.assertEqual(stitch_side_by_side([str(left), str(right)],
                                                 str(out)), (6, 3))
            with Image.open(out) as stitched:
                self.assertEqual(stitched.size, (6, 3))
                # Left half is red; the right half starts at x=2.
                self.assertEqual(stitched.getpixel((0, 0)), (255, 0, 0))
                self.assertEqual(stitched.getpixel((2, 0)), (0, 0, 255))
                # Shorter (right) image is top-aligned: (2, 1) is canvas.
                self.assertEqual(stitched.getpixel((2, 1)), (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
