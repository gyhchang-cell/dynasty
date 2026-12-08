"""Guards for exact pixel preservation and signed or metadata-bearing inputs."""
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image, PngImagePlugin

from compact_core_textures import compact_core, optimize_texture, plain_texture


def sample(red, level, metadata=None):
    out = BytesIO()
    Image.new('RGBA', (100, 100), (red, 0, 0, 0)).save(
        out, 'PNG', compress_level=level, pnginfo=metadata)
    return out.getvalue()


class CompressionTest(unittest.TestCase):
    def test_accepts_identical_transparent_pixels(self):
        source = sample(100, 0)
        smaller = sample(100, 9)
        with patch('compact_core_textures.subprocess.run') as run:
            run.return_value.stdout = smaller
            self.assertEqual(optimize_texture(source, 'oxipng'), smaller)

    def test_refuses_change_to_rgb_even_under_zero_alpha(self):
        with patch('compact_core_textures.subprocess.run') as run:
            run.return_value.stdout = sample(0, 9)
            with self.assertRaisesRegex(ValueError, 'pixel verification'):
                optimize_texture(sample(100, 0), 'oxipng')

    def test_preserves_provenance_chunks_verbatim(self):
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text('Author', 'Dynasty')
        original = sample(100, 0, metadata)
        self.assertFalse(plain_texture(original))
        self.assertEqual(optimize_texture(original, 'unused'), original)

    def test_signed_archive_is_rejected_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'core.jar'
            output = Path(directory) / 'output.jar'
            with zipfile.ZipFile(source, 'w') as archive:
                archive.writestr('META-INF/MODS.SF', 'signature')
            with self.assertRaisesRegex(ValueError, '签名'):
                compact_core(source, output, 'unused')
            self.assertFalse(output.exists())
