import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import mflux_studio.cli as cli


class _FakeResult:
    returncode = 0


def _opt(cmd, name):
    """Return the value that follows ``name`` in a command argument list."""
    return cmd[cmd.index(name) + 1]


class TestDeviceAll(unittest.TestCase):
    """``--device all`` runs the mode once per size preset, in order."""

    EXPECTED_SIZES = [
        ("square", "1328", "1328"),
        ("ipad", "1472", "1104"),
        ("mac_book_pro", "1584", "1056"),
        ("monitor_laptop", "1664", "928"),
        ("phone", "928", "1664"),
    ]

    def run_cli(self, argv):
        """Run the CLI with ``run_command`` mocked; return the mock."""
        with mock.patch.object(cli, "run_command",
                               return_value=_FakeResult()) as mocked:
            cli.main(argv)
        return mocked

    def test_generate_all_runs_every_preset_in_order(self):
        mocked = self.run_cli([
            "--mode", "generate", "--prompt", "a fox",
            "--output", "fox", "--device", "all",
        ])
        calls = mocked.call_args_list
        self.assertEqual(len(calls), len(self.EXPECTED_SIZES))
        for call, (name, width, height) in zip(calls, self.EXPECTED_SIZES):
            cmd = call.args[0]
            self.assertEqual(_opt(cmd, "--width"), width)
            self.assertEqual(_opt(cmd, "--height"), height)
            # Filename: output_<device>_<ts>_<seed>.png (no seq for one image).
            output = _opt(cmd, "--output")
            self.assertRegex(
                output,
                rf"^fox_{name}_\d{{8}}_\d{{6}}_\d{{1,10}}\.png$")

    def test_generate_all_num_images_is_per_size(self):
        mocked = self.run_cli([
            "--mode", "generate", "--prompt", "a fox",
            "--output", "fox", "--device", "all", "--num_images", "2",
        ])
        calls = mocked.call_args_list
        # 5 presets x 2 images = 10 generations.
        self.assertEqual(len(calls), 2 * len(self.EXPECTED_SIZES))
        for index, call in enumerate(calls):
            cmd = call.args[0]
            name, width, height = self.EXPECTED_SIZES[index // 2]
            self.assertEqual(_opt(cmd, "--width"), width)
            self.assertEqual(_opt(cmd, "--height"), height)
            # Sequence suffix _1/_2 between device name and timestamp (the
            # padding length follows the --num_images string, as in bash).
            output = _opt(cmd, "--output")
            self.assertRegex(
                output,
                rf"^fox_{name}_[12]_\d{{8}}_\d{{6}}_\d{{1,10}}\.png$")

    def test_generate_all_fixed_seed_reused_across_sizes(self):
        mocked = self.run_cli([
            "--mode", "generate", "--prompt", "a fox",
            "--output", "fox", "--device", "all", "--seed", "42",
        ])
        for call in mocked.call_args_list:
            self.assertEqual(_opt(call.args[0], "--seed"), "42")

    def test_generate_single_preset_naming_unchanged(self):
        mocked = self.run_cli([
            "--mode", "generate", "--prompt", "a fox",
            "--output", "fox", "--device", "ipad",
        ])
        calls = mocked.call_args_list
        self.assertEqual(len(calls), 1)
        cmd = calls[0].args[0]
        # No device name in the filename for a single preset.
        self.assertRegex(
            _opt(cmd, "--output"),
            r"^fox_\d{8}_\d{6}_\d{1,10}\.png$")

    def test_expand_all_prepares_and_generates_per_size(self):
        mocked = self.run_cli([
            "--mode", "expand", "--device", "all",
            "--image-paths", "input/photo.png", "--output", "expanded",
            "--num_images", "1",
        ])
        calls = mocked.call_args_list
        # One prepare + one generate call per preset.
        self.assertEqual(len(calls), 2 * len(self.EXPECTED_SIZES))
        for index, call in enumerate(calls):
            cmd = call.args[0]
            name, width, height = self.EXPECTED_SIZES[index // 2]
            self.assertEqual(_opt(cmd, "--width"), width)
            self.assertEqual(_opt(cmd, "--height"), height)
            if index % 2 == 0:
                # Prepare step: temp file carries the device name too.
                self.assertIn("mflux_studio.prepare_expansion", cmd)
                self.assertRegex(
                    _opt(cmd, "--output"),
                    rf"^expanded_{name}_prepared_\d{{8}}_\d{{6}}\.png$")
            else:
                self.assertEqual(cmd[0], "mflux-generate-qwen-edit")
                self.assertRegex(
                    _opt(cmd, "--output"),
                    rf"^expanded_{name}_\d{{8}}_\d{{6}}_\d{{1,10}}\.png$")

    def test_expand_all_seed_conflict_still_errors(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_cli([
                "--mode", "expand", "--device", "all",
                "--image-paths", "input/photo.png", "--output", "expanded",
                "--seed", "42", "--num_images", "2",
            ])
        self.assertEqual(ctx.exception.code, 1)

    def test_generate_all_seed_conflict_still_errors(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_cli([
                "--mode", "generate", "--prompt", "a fox",
                "--output", "fox", "--device", "all",
                "--seed", "42", "--num_images", "2",
            ])
        self.assertEqual(ctx.exception.code, 1)

    def test_style_rejects_device_all(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_cli([
                "--mode", "style", "--style", "pixar",
                "--image-path", "input/photo.png", "--output", "styled",
                "--device", "all",
            ])
        self.assertEqual(ctx.exception.code, 1)

    def test_style_markdown_rejects_device_all(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_cli([
                "--mode", "style-markdown", "--style-file", "style.md",
                "--image-path", "input/photo.png", "--output", "styled",
                "--device", "all",
            ])
        self.assertEqual(ctx.exception.code, 1)

    def test_upscale_rejects_device_all(self):
        with self.assertRaises(SystemExit) as ctx:
            self.run_cli([
                "--mode", "upscale", "--image-path", "input/photo.png",
                "--output", "big.png", "--device", "all",
            ])
        self.assertEqual(ctx.exception.code, 1)

    def test_resolve_device_sizes(self):
        self.assertIsNone(cli.resolve_device_sizes(""))
        self.assertIsNone(cli.resolve_device_sizes("nope"))
        self.assertEqual(
            cli.resolve_device_sizes("ipad"), [("ipad", (1472, 1104))])
        self.assertEqual(
            cli.resolve_device_sizes("macbook-pro"),
            [("mac_book_pro", (1584, 1056))])
        self.assertEqual(
            cli.resolve_device_sizes("all"), list(cli.DEVICE_PRESETS.items()))


if __name__ == "__main__":
    unittest.main()