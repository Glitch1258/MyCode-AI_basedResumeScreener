"""System: verify Blocks UI assembles without launching a server."""
import pytest

pytestmark = pytest.mark.system


def test_main_interface_builds():
    from app import create_gradio_interface
    interface = create_gradio_interface()
    assert interface is not None


def test_upload_interface_builds():
    from upload_ui import build_upload_interface
    ui = build_upload_interface()
    assert ui is not None