# Website OCR: private local runtime and existing HTTP contract

Scope: vida-ai.solarsanj.ir file upload, extraction and text context. This is an
independent PR based on main after PR 60. No deployment or production setting
change is performed by this PR.

## Runtime

The Docker image installs Tesseract, the `fas` and `eng` language packs and
Poppler. `Pillow==13.0.0` handles bounded image decoding. When no HTTP OCR URL is
configured, the website selects the local adapter only if the actual binaries
and both language packs are available. Uploaded bytes stay on the host. A
configured HTTP adapter retains priority; failure is not silently sent to a
second provider. Custom language data may be selected with the administrator-only
`VIDA_OCR_TESSDATA_DIR` setting.

On a non-Docker Debian/Ubuntu host, the corresponding system packages are
`tesseract-ocr tesseract-ocr-eng tesseract-ocr-fas poppler-utils`. Installing them
and deploying this code are rollout work; neither has been done on production.

The local path limits a website document to 20 pages, images to 25 million
pixels/one frame, OCR output to 2 MB and OCR processing to 30 seconds per adapter
call. PDF pages are rasterized sequentially with a 2500-pixel longest edge.
Only one local OCR document runs per application process; a busy engine returns
a retryable unread result rather than starting unbounded parallel decodes.
Subprocesses use fixed commands, no shell, generic temporary filenames and
private temporary directories. Decoding/health checks add bounded overhead;
the 30-second figure is not an end-to-end HTTP latency guarantee.

## Existing external OCR contract

`VIDA_OCR_SERVICE_URL` is a **base URL of an actually deployed compatible
service**, not a public URL of the user's file. No example external endpoint is
invented here. `VIDA_OCR_SERVICE_TOKEN`, when supplied, is sent as
`Authorization: Bearer ...`. `HttpOCRServiceAdapter` uses:

* `GET {base}/health`: successful HTTP status, optional JSON `provider` string;
  timeout is at most 5 seconds.
* `POST {base}/ocr`: multipart field `file`, containing the original bytes,
  filename and MIME type; default timeout is 25 seconds.
* Response: the real `app.platform.document_intelligence.OCRResult` schema:
  `engine`, optional `engine_version`, nonempty `pages`, `mean_confidence` in
  [0,1] and `languages`. Each page has a one-based `page` and `blocks` containing
  text, confidence and reading order, optionally lines/tokens/bounding boxes.

Remote endpoint authentication/network policy remains the operator's
responsibility. This PR does not configure or claim a running remote service.

## Extraction and uncertainty

Digital PDF pages use native text. Only pages below the native-text threshold
are submitted together for OCR; results are mapped back to original page
numbers, including nested blocks/lines/tokens. If OCR fails for a mixed PDF,
usable native text is preserved and unread page numbers are reported.

Repeated tab-separated OCR columns are preserved as conservative table cells.
This is not a semantic reconstruction of every table or every merged cell.
Bounding boxes and OCR confidence stay in the document extraction contract.
Low-confidence/empty pages and low-confidence tokens produce warnings. All OCR
numbers, units and equipment identities require confirmation before engineering
use. The existing assistant argument filter is not relaxed to accept file
numbers automatically. OCR confidence is an engine score, not a calibrated
probability or engineering verification.

Uploads remain owner-scoped. Duplicate successful extraction is reused only
for the same owner, content hash and filename. Fixed striped locks prevent
simultaneous duplicate processing without an unbounded lock registry. Unread
results may be retried. A retained partial extraction is cached; deleting its
owned stored copies permits a fresh extraction. No public file URL or content
logging is added. Upload reading stops at the configured byte limit plus one.

The UI reports reading/extracted/unread status and required OCR confirmation.
Environment variable names remain in administrator diagnostics.

## Actual verification and limits

`tests/test_local_ocr.py` separates mocked contracts from opt-in real local
Tesseract/Poppler tests. Set `VIDA_LOCAL_OCR_LIVE=1` in an isolated test environment;
the tests need the binaries, both language packs and a Persian-capable test font.
No model API key is used for those tests.

`docs/OCR_LOCAL_VALIDATION.json` records actual OCR output, image hashes, engine
version, timing and page mapping for synthetic nonconfidential Persian text,
a panel specification table, a bill and a mixed PDF. The tested target numbers
and panel model were preserved. Some Persian words and the printed currency
unit were misrecognized; the raw output is retained rather than corrected or
hidden. This validates an operational local extraction path, not perfect OCR,
image understanding, manufacturer specifications or bill/calculation accuracy.

The current model adapter still has no live-verified image-input path in this
environment: no authorized model key was available. OCR text is passed through
the existing private-file context. Sending only a filename is not treated as
vision support, and successful OCR is not claimed as successful visual reasoning.

Primary references:
https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html
https://pillow.readthedocs.io/en/stable/reference/Image.html
https://developers.openai.com/api/docs/guides/images-vision
