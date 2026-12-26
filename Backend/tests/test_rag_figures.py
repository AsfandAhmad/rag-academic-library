"""Upload -> ask -> figures -> images, with the real figures module."""
import io

import core.figures
import pytest
from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

import routes.figures
from core.citations import content_stems
from test_rag_pipeline import DANCE, FakeReranker, app, ask, client, login, upload  # noqa: F401  (fixtures)

pytestmark = pytest.mark.skipif(
    not hasattr(core.figures, "PDFIUM_LOCK"), reason="core/figures.py is still the stub on this branch")


def pdf_with_figure():
    picture = Image.new("RGB", (640, 400), "white")
    draw = ImageDraw.Draw(picture)
    for i, height in enumerate((120, 210, 300, 170)):
        draw.rectangle([60 + i * 140, 380 - height, 160 + i * 140, 380], fill=(40 + i * 50, 90, 160))
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=(595, 842))
    pdf.drawString(56, 780, "Honeybees communicate the location of flowers through the waggle dance.")
    pdf.drawImage(ImageReader(picture), 120, 500, width=352, height=220)
    pdf.drawString(120, 480, "Figure 1: Honeybees communicate the location of flowers with the waggle dance")
    pdf.showPage()
    pdf.drawString(56, 780, "Rhyolite lava is thick and slow, because its silica content is high.")
    pdf.save()
    return out.getvalue()


def test_upload_ask_figures(client, login, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(core.figures, "STORAGE_DIR", tmp_path)
    client.app.include_router(routes.figures.router, prefix="/figures")
    uploaded = upload(client, pdf_with_figure(), "bees.pdf")
    assert uploaded["figures"] == 1

    # Any shared word counts as very relevant: the stand-in scorer is not calibrated like the real one.
    monkeypatch.setattr(FakeReranker, "score", lambda self, query, texts: [
        0.99 if content_stems(query) & content_stems(t) else 0.0 for t in texts])
    body = ask(client, DANCE)
    [figure] = body["figures"]
    assert set(figure) == {"id", "doc_id", "filename", "page", "caption", "url", "score"}
    assert (figure["doc_id"], figure["page"]) == (uploaded["document_id"], 1)
    assert figure["page"] in {s["page"] for s in body["sources"]}

    image = client.get(figure["url"])
    page = client.get(f"/upload/{figure['doc_id']}/pages/{figure['page']}")
    assert image.content.startswith(b"\x89PNG") and page.content.startswith(b"\x89PNG")

    assert ask(client, "Why is rhyolite lava thick?")["figures"] == []

    login()
    assert client.get(figure["url"]).status_code == 404
