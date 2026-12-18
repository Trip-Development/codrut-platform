"""Plicul 301: Pillow 13 și pazele pe imaginile încărcate de trainer.

Imagini mici, făcute în test. Fără imagini mari și fără fișiere-capcană.
"""

from io import BytesIO
from pathlib import Path
from uuid import uuid4

import PIL
import pytest
from PIL import Image, ImageCms, features
from pydantic import SecretStr

from codrut.core.config import Settings
from codrut.modules.communications.assets import _normalize_image, store_campaign_asset

CULORI = [(200, 10, 10), (10, 200, 10), (10, 10, 200)]


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        campaign_asset_dir=str(tmp_path),
        campaign_asset_signing_secret=SecretStr("campaign-asset-test-secret"),
    )


def _animat(image_format: str) -> bytes:
    cadre = [Image.new("RGB", (8, 8), color=culoare) for culoare in CULORI]
    output = BytesIO()
    cadre[0].save(
        output, format=image_format, save_all=True, append_images=cadre[1:], duration=100, loop=0
    )
    content = output.getvalue()
    with Image.open(BytesIO(content)) as source:
        assert getattr(source, "n_frames", 1) == 3, "imaginea de intrare trebuie să fie animată"
    return content


def _incarca(tmp_path: Path, content: bytes, content_type: str) -> bytes:
    asset = store_campaign_asset(
        settings=_settings(tmp_path),
        content=content,
        content_type=content_type,
        original_file_name="imagine",
        owner_id=uuid4(),
    )
    return (tmp_path / asset.file_name).read_bytes()


def _verifica_un_singur_cadru(tmp_path: Path, image_format: str, content_type: str) -> None:
    stored = _incarca(tmp_path, _animat(image_format), content_type)
    with Image.open(BytesIO(stored)) as image:
        assert image.format == image_format
        assert image.size == (8, 8)
        assert getattr(image, "n_frames", 1) == 1


def test_c0_pillow_e_pe_seria_13() -> None:
    assert int(PIL.__version__.split(".")[0]) >= 13


def test_c1_png_animat_iese_cu_un_singur_cadru(tmp_path: Path) -> None:
    _verifica_un_singur_cadru(tmp_path, "PNG", "image/png")


def test_c2_gif_animat_iese_cu_un_singur_cadru(tmp_path: Path) -> None:
    _verifica_un_singur_cadru(tmp_path, "GIF", "image/gif")


def test_c3_webp_animat_iese_cu_un_singur_cadru(tmp_path: Path) -> None:
    if not features.check("webp"):
        pytest.skip("Pillow-ul de pe mașina aceasta nu scrie WEBP")
    _verifica_un_singur_cadru(tmp_path, "WEBP", "image/webp")


def test_c4_jpeg_iese_fara_exif_si_fara_profil_de_culoare(tmp_path: Path) -> None:
    exif = Image.Exif()
    exif[0x010E] = "descriere inventata 301"
    profil = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    output = BytesIO()
    Image.new("RGB", (8, 8), color=CULORI[0]).save(
        output, format="JPEG", exif=exif, icc_profile=profil
    )
    with Image.open(BytesIO(output.getvalue())) as source:
        assert "exif" in source.info
        assert "icc_profile" in source.info

    stored = _incarca(tmp_path, output.getvalue(), "image/jpeg")

    assert b"descriere inventata 301" not in stored
    with Image.open(BytesIO(stored)) as image:
        assert image.format == "JPEG"
        assert "exif" not in image.info
        assert "icc_profile" not in image.info


def test_c5_paza_de_bomba_de_decompresie_e_pornita(tmp_path: Path) -> None:
    assert Image.MAX_IMAGE_PIXELS is not None
    assert _settings(tmp_path).campaign_asset_max_pixels <= Image.MAX_IMAGE_PIXELS


def test_c6_aceeasi_intrare_da_aceeasi_iesire(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    for image_format, content_type in (
        ("JPEG", "image/jpeg"),
        ("PNG", "image/png"),
        ("WEBP", "image/webp"),
        ("GIF", "image/gif"),
    ):
        source = Image.new("RGB", (8, 8), color=CULORI[0])
        source.paste(CULORI[2], (0, 0, 4, 4))
        output = BytesIO()
        source.save(output, format=image_format)
        rulari = []
        for _ in range(2):
            with Image.open(
                BytesIO(_normalize_image(output.getvalue(), content_type, settings))
            ) as image:
                rulari.append(
                    (image.format, image.size, image.mode, image.convert("RGBA").tobytes())
                )
        assert rulari[0] == rulari[1]
        assert rulari[0][:2] == (image_format, (8, 8))
