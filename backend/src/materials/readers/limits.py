"""Fixed numeric limits for every document reader process (03-B and 03-C).

These values are the contract used by the reader sandbox, the parse Run handler and
the verification records. They are intentionally independent from the HTTP upload
limits: an accepted original still gets its own bounded reader budget.
"""

from __future__ import annotations

# One original file handed to a reader process.
MAX_INPUT_BYTES = 25 * 1024 * 1024
# Bounded worker JSON output; exceeding it terminates the reader.
MAX_OUTPUT_BYTES = 4 * 1024 * 1024
# Wall-clock budget for one original file, shared by its whole reader run.
WALL_SECONDS = 30
# Windows Job Object hard memory cap for the reader process.
MEMORY_MB = 512
# Pages read from one PDF original.
PDF_MAX_PAGES = 500
# Extracted text kept for one page before truncation.
PDF_MAX_PAGE_CHARS = 200_000
# Extracted text kept across all pages of one PDF.
PDF_MAX_TOTAL_CHARS = 1_500_000
# Cumulative decoded content-stream bytes read while walking pages.
PDF_CONTENT_STREAM_BYTES = 64 * 1024 * 1024

# Office readers share the same process budgets and add structural budgets (03-C).
OFFICE_MAX_BLOCKS = 2_000
OFFICE_MAX_SLIDES = 300
OFFICE_MAX_SHAPES = 5_000
OFFICE_MAX_SHEETS = 50
OFFICE_MAX_ROWS = 2_000
OFFICE_MAX_CELLS = 20_000
OFFICE_MAX_BLOCK_CHARS = 20_000
OFFICE_MAX_TOTAL_CHARS = 1_500_000
DOCX_MAX_IMAGE_BYTES = 512 * 1024
DOCX_MAX_TOTAL_IMAGE_BYTES = 1024 * 1024
DOCX_MAX_IMAGES = 20
DOCX_MAX_IMAGE_PIXELS = 20_000_000

DOCUMENT_LIMITS = {
    "max_input_bytes": MAX_INPUT_BYTES,
    "max_output_bytes": MAX_OUTPUT_BYTES,
    "wall_seconds": WALL_SECONDS,
    "memory_mb": MEMORY_MB,
    "pdf_max_pages": PDF_MAX_PAGES,
    "pdf_max_page_chars": PDF_MAX_PAGE_CHARS,
    "pdf_max_total_chars": PDF_MAX_TOTAL_CHARS,
    "pdf_content_stream_bytes": PDF_CONTENT_STREAM_BYTES,
    "office_max_blocks": OFFICE_MAX_BLOCKS,
    "office_max_slides": OFFICE_MAX_SLIDES,
    "office_max_shapes": OFFICE_MAX_SHAPES,
    "office_max_sheets": OFFICE_MAX_SHEETS,
    "office_max_rows": OFFICE_MAX_ROWS,
    "office_max_cells": OFFICE_MAX_CELLS,
    "office_max_block_chars": OFFICE_MAX_BLOCK_CHARS,
    "office_max_total_chars": OFFICE_MAX_TOTAL_CHARS,
    "docx_max_image_bytes": DOCX_MAX_IMAGE_BYTES,
    "docx_max_total_image_bytes": DOCX_MAX_TOTAL_IMAGE_BYTES,
    "docx_max_images": DOCX_MAX_IMAGES,
    "docx_max_image_pixels": DOCX_MAX_IMAGE_PIXELS,
}
