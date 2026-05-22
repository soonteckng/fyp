"""
Resume Parser
Extracts raw text from PDF, DOCX, and TXT resume files.
Uses multiple libraries with fallback to handle diverse formats.
"""

import os
import pdfplumber
from PyPDF2 import PdfReader
from docx import Document


class ResumeParser:
    """Extracts raw text from resume files of various formats."""

    SUPPORTED_FORMATS = ['.pdf', '.docx', '.txt']

    def __init__(self, verbose=True):
        self.verbose = verbose

    def parse(self, filepath):
        """
        Main entry point. Returns extracted text from the resume file.

        Args:
            filepath (str): Path to the resume file.

        Returns:
            dict: {
                'text': str,           # Extracted and cleaned text
                'char_count': int,     # Number of characters
                'word_count': int,     # Approximate word count
                'method': str,         # Which parser succeeded
                'filepath': str,       # Original file path
                'success': bool        # Whether extraction succeeded
            }

        Raises:
            FileNotFoundError: If the file doesn't exist.
            ValueError: If the file format isn't supported.
        """
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"File not found: {filepath}")

        ext = os.path.splitext(filepath)[1].lower()
        if ext not in self.SUPPORTED_FORMATS:
            raise ValueError(
                f"Unsupported format: {ext}. "
                f"Supported formats: {', '.join(self.SUPPORTED_FORMATS)}"
            )

        # Route to the correct parser
        if ext == '.pdf':
            text, method = self._parse_pdf(filepath)
        elif ext == '.docx':
            text, method = self._parse_docx(filepath)
        elif ext == '.txt':
            text, method = self._parse_txt(filepath)

        cleaned = self._clean(text)
        success = len(cleaned.strip()) >= 50  # Sanity check

        return {
            'text': cleaned,
            'char_count': len(cleaned),
            'word_count': len(cleaned.split()),
            'method': method,
            'filepath': filepath,
            'success': success
        }

    def _parse_pdf(self, filepath):
        """
        Try pdfplumber first (better for complex layouts).
        Fall back to PyPDF2 if pdfplumber returns nothing useful.
        """
        # Attempt 1: pdfplumber
        try:
            text = ""
            with pdfplumber.open(filepath) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + "\n"
            if len(text.strip()) >= 50:
                self._log(f"PDF parsed with pdfplumber: {filepath}")
                return text, 'pdfplumber'
            else:
                self._log(
                    "pdfplumber returned insufficient text, trying PyPDF2...")
        except Exception as e:
            self._log(f"pdfplumber failed: {e}. Trying PyPDF2...")

        # Attempt 2: PyPDF2
        try:
            reader = PdfReader(filepath)
            text = ""
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
            if len(text.strip()) >= 50:
                self._log(f"PDF parsed with PyPDF2: {filepath}")
                return text, 'pypdf2'
        except Exception as e:
            raise RuntimeError(
                f"Both PDF parsers failed on {filepath}: {e}. "
                f"The PDF may be scanned/image-based (OCR not yet supported)."
            )

        raise RuntimeError(
            f"Could not extract sufficient text from {filepath}. "
            f"The PDF may be scanned/image-based."
        )

    def _parse_docx(self, filepath):
        """Extract text from a .docx file using python-docx."""
        try:
            doc = Document(filepath)
            # Extract paragraphs
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            # Also extract text from tables (resumes often use tables)
            for table in doc.tables:
                for row in table.rows:
                    for cell in row.cells:
                        if cell.text.strip():
                            paragraphs.append(cell.text.strip())
            text = "\n".join(paragraphs)
            self._log(f"DOCX parsed: {filepath}")
            return text, 'python-docx'
        except Exception as e:
            raise RuntimeError(f"Failed to parse DOCX {filepath}: {e}")

    def _parse_txt(self, filepath):
        """Read a plain text file with encoding fallback."""
        encodings = ['utf-8', 'latin-1', 'cp1252']
        for enc in encodings:
            try:
                with open(filepath, 'r', encoding=enc) as f:
                    text = f.read()
                self._log(f"TXT parsed with {enc}: {filepath}")
                return text, f'txt-{enc}'
            except UnicodeDecodeError:
                continue
        raise RuntimeError(
            f"Could not decode {filepath} with any common encoding.")

    def _clean(self, text):
        """
        Light cleaning only. Preserves structure so NER can work later.
        - Strips leading/trailing whitespace per line
        - Removes empty lines
        - Collapses excessive spaces but keeps line breaks
        """
        if not text:
            return ""

        lines = []
        for line in text.split('\n'):
            stripped = line.strip()
            if stripped:
                # Collapse multiple internal spaces into one
                cleaned_line = ' '.join(stripped.split())
                lines.append(cleaned_line)

        return '\n'.join(lines)

    def _log(self, message):
        if self.verbose:
            print(f"[ResumeParser] {message}")


# ===== Test harness =====
# Run this file directly to test on a sample resume
if __name__ == "__main__":
    import sys

    parser = ResumeParser(verbose=True)

    # Default test file - change this path to test your own resume
    if len(sys.argv) > 1:
        test_file = sys.argv[1]
    else:
        test_file = "../data/raw/test_resume.pdf"

    print(f"\n{'='*60}")
    print(f"Testing parser on: {test_file}")
    print('='*60)

    try:
        result = parser.parse(test_file)
        print(f"\nSuccess: {result['success']}")
        print(f"Method:  {result['method']}")
        print(f"Chars:   {result['char_count']}")
        print(f"Words:   {result['word_count']}")
        print(f"\n--- First 500 characters of extracted text ---")
        print(result['text'][:500])
        print("...")
        print(f"\n--- Last 200 characters ---")
        print(result['text'][-200:])
    except FileNotFoundError as e:
        print(f"\nERROR: {e}")
        print(f"Put a test resume at the path above and try again.")
    except Exception as e:
        print(f"\nPARSING FAILED: {e}")
