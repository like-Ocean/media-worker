import subprocess
import sys
import zipfile
from pathlib import Path


def extract(source, limit):
    extension = source.suffix
    if extension in ('.txt', '.md'):
        with source.open(encoding='utf-8-sig') as stream:
            yield stream.read(limit + 1)
    elif extension == '.pdf':
        import pdfplumber
        with pdfplumber.open(source) as pdf:
            for number, page in enumerate(pdf.pages, 1):
                text = page.extract_text()
                page.close()
                if text:
                    yield f'=== Страница {number} ===\n{text}'
    elif extension == '.docx':
        from docx import Document
        with zipfile.ZipFile(source) as archive:
            if sum(item.file_size for item in archive.infolist()) > 128 * 1024 ** 2:
                raise OverflowError
        for paragraph in Document(source).paragraphs:
            yield paragraph.text
    elif extension == '.doc':
        yield subprocess.check_output(['antiword', str(source)]).decode()
    else:
        yield subprocess.check_output(['tesseract', str(source), 'stdout', '-l', 'rus+eng']).decode()


def main():
    limit = int(sys.argv[2])
    total = 0
    with open('output.txt', 'w', encoding='utf-8') as output:
        for part in extract(Path(sys.argv[1]), limit):
            total += len(part)
            if total > limit:
                raise OverflowError
            for line in part.replace('\x00', '').splitlines():
                if line.strip():
                    print(line.strip(), file=output)


if __name__ == '__main__':
    try:
        main()
    except OverflowError:
        sys.exit(2)
    except (FileNotFoundError, ImportError):
        sys.exit(3)
