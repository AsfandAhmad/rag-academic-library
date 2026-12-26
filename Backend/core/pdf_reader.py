"""Reads untrusted PDFs in a separate process, so a malicious file can neither hang nor exhaust the server."""
import json
import subprocess
import sys

MAX_PAGES = 500
MAX_PAGE_CHARS = 60_000        # a dense printed page holds about 10,000
MAX_TOTAL_CHARS = 1_500_000
MAX_MEMORY = 1024 ** 3
READ_SECONDS = 60
DRAW_SECONDS = 20
PAGE_IMAGE_WIDTH, PAGE_IMAGE_HEIGHT = 1200, 3600


class PdfError(Exception):
    """The PDF cannot be used; the message is safe to show to users."""


def _run(args: list, data: bytes, seconds: int) -> bytes:
    try:
        done = subprocess.run([sys.executable, "-I", __file__, *args], input=data, capture_output=True, timeout=seconds)
    except subprocess.TimeoutExpired as exc:
        raise PdfError("This PDF took too long to read. Please try a simpler copy.") from exc
    if done.returncode == 3:
        raise PdfError(done.stderr.decode())
    if done.returncode != 0:
        print(f"PDF reader failed ({done.returncode}): {done.stderr[-500:]!r}")
        raise PdfError("This PDF could not be opened. It may be damaged, locked with a password or too complex.")
    return done.stdout


def read_pages(data: bytes) -> list[str]:
    """The raw text of every page."""
    return json.loads(_run(["text"], data, READ_SECONDS))


def draw_page(data: bytes, number: int) -> bytes:
    """PNG of one page (1-based)."""
    return _run(["draw", str(number)], data, DRAW_SECONDS)


def _refuse(message: str):
    sys.stderr.write(message)
    sys.exit(3)


def _main():
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MAX_MEMORY, MAX_MEMORY))
        resource.setrlimit(resource.RLIMIT_CPU, (READ_SECONDS, READ_SECONDS))
    except ImportError:
        pass  # Windows: only the time limit applies
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(sys.stdin.buffer.read())
    if sys.argv[1] == "draw":
        page = pdf[int(sys.argv[2]) - 1]
        width, height = page.get_size()
        scale = min(PAGE_IMAGE_WIDTH / width, PAGE_IMAGE_HEIGHT / height)
        page.render(scale=scale).to_pil().save(sys.stdout.buffer, format="PNG")
        return

    if len(pdf) > MAX_PAGES:
        _refuse(f"This PDF is too long. The limit is {MAX_PAGES} pages.")
    pages, total = [], 0
    for page in pdf:
        textpage = page.get_textpage()
        count = textpage.count_chars()
        total += count
        if count > MAX_PAGE_CHARS or total > MAX_TOTAL_CHARS:
            _refuse("This PDF contains too much text to index. Please split it into smaller files.")
        pages.append(textpage.get_text_range())
        textpage.close()
        page.close()
    sys.stdout.write(json.dumps(pages))


if __name__ == "__main__":
    _main()
