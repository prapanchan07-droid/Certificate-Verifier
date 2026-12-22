"""NPTEL certificate verification.

There is no trained ML model for NPTEL yet and no template for the tamper
comparison, so the verdict comes from three things only: the QR (must be on
nptel.ac.in over HTTPS), consistency of the printed fields (roll number vs
session year, score arithmetic, QR vs roll number) and, if enabled, a lookup
of the QR URL on the NPTEL portal. GENUINE is only issued when the portal
confirms the roll number; otherwise the best outcome is UNVERIFIED.
"""

from __future__ import annotations

import html
import io
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
import requests
from fastapi import HTTPException, UploadFile

from urllib.parse import parse_qs, unquote, urljoin, urlparse

from app.core.qr_engine import QREngine
from app.parsers import nptel_parser
from app.services.base_verification import BaseVerificationService

_FOOTER_REGION = (0.84, 1.0)
_LOOKUP_TIMEOUT = (3, 8)
_MAX_PORTAL_BYTES = 8 * 1024 * 1024
_clean = nptel_parser._clean_line
_PORTAL_HOSTS = ("nptel.ac.in", "archive.nptel.ac.in")  # archive.* is also covered as a subdomain
_IFRAME_RE = re.compile(rb"<iframe\b[^>]*?\bsrc\s*=\s*[\"']([^\"']+)[\"']", re.I)
_REDIRECT_STATUSES = (301, 302, 307, 308)
_GCS_HOST = "storage.googleapis.com"
# Signed certificate PDFs live under one of these bucket paths (update when NPTEL
# starts a new session folder), or are signed by NPTEL's service account.
_GCS_PATH_PREFIXES = ("/2026-mar-halltickets/certificate-generation-mar26/",)
_GCS_SERVICE_ACCOUNT = "nptel-exam.iam.gserviceaccount.com"
_CERT_ID_RE = re.compile(r"(?:NOC|NPTEL)\d{2}[A-Z]{2,4}\d{1,4}S\d{6,}", re.I)
_MIN_PDF_TEXT_CHARS = 40  # less than this = flattened/scanned PDF, use OCR

CHECK_LABELS = {
    "roll_format": "Roll number has the NPTEL format",
    "roll_matches_session_year": "Roll number year matches the course session",
    "session_is_valid": "Course session is a real NPTEL session",
    "score_ranges": "Assignment and exam scores are in range",
    "score_adds_up": "Assignment + exam scores add up to the consolidated score",
    "qr_matches_roll": "QR link names the same roll number",
}


def decide(qr: Dict[str, Any], fields: Dict[str, Any], checks: Dict[str, Optional[bool]],
           official: Dict[str, Any], looks_like_nptel: bool) -> Tuple[str, int, str, List[str]]:
    """(verdict, confidence, reason, explanation lines). Pure, so it is unit-tested."""
    qr_present = qr.get("status") == "SCANNED"
    qr_auth = bool(qr_present and qr.get("domain_authenticity"))
    qr_https = bool(qr.get("is_secure"))
    failed = [k for k, v in checks.items() if v is False]
    notes: List[str] = []

    if not looks_like_nptel:
        return ("SUSPICIOUS", 20, "This does not read as an NPTEL certificate.",
                ["No NPTEL certificate text was found. Check the upload."])

    if qr_present and not qr_auth:
        return ("FAKE", 15, "The QR code does not point to nptel.ac.in.",
                ["QR host: %s (not an NPTEL domain)." % (qr.get("domain") or "unknown")])

    if qr_auth:
        notes.append("QR points to %s%s." % (qr.get("domain"),
                                            "" if qr_https else " over plain HTTP"))
    else:
        notes.append("No readable QR code was found.")
    notes += ["Failed check: %s." % CHECK_LABELS.get(k, k) for k in failed]

    if qr_auth and checks.get("qr_matches_roll") is False:
        return ("FAKE", 20, "The QR code belongs to a different roll number than the one printed.",
                notes)

    if official.get("compared") and qr_auth and qr_https and not official.get("matched"):
        core = official.get("core_mismatch", [])
        if "roll_no_match" in core or len(core) >= 2:
            return ("FAKE", 30, "The certificate on the NPTEL portal does not match the uploaded one.",
                    notes + ["Portal mismatch: %s." % ", ".join(core)])
        if core:
            return ("SUSPICIOUS", 45, "A key field differs from the NPTEL portal's copy.",
                    notes + ["Portal mismatch: %s." % ", ".join(core)])

    hint = []
    if official.get("compared"):
        unread = [k for k in ("candidate_name_match", "course_title_match")
                  if official.get("checks", {}).get(k) is None]
        if official.get("notes") or unread:
            hint = ["Some fields on the uploaded image read poorly (%s). A sharper or tighter crop "
                    "of the certificate would allow a full comparison." % ", ".join(
                        sorted(set(n.replace("_ocr_noise", "").replace("_ocr_noisy", "").replace("_", " ")
                                   for n in official.get("notes", []))
                               | set(k.replace("_match", "").replace("_", " ") for k in unread)))]
    notes = notes + hint
    if official.get("recovered"):
        notes = notes + ["%s was re-read from its own band of the image and matches the portal."
                         % ", ".join(r.replace("_", " ") for r in official["recovered"]).capitalize()]

    if official.get("matched") and qr_auth and qr_https:
        if failed:
            return ("SUSPICIOUS", 65, "The portal confirms the roll number, but printed details disagree.",
                    notes)
        notes.append("Roll number, name and score match the certificate on the NPTEL portal.")
        return ("GENUINE", 90 if official.get("notes") else 95,
                "The NPTEL portal confirms this certificate.", notes)

    if official.get("compared") and qr_auth and qr_https:
        differs = [k for k, v in official.get("checks", {}).items() if v is False]
        if differs:
            return ("SUSPICIOUS", 50, "A detail differs from the NPTEL portal's copy.",
                    notes + ["Portal mismatch: %s." % ", ".join(differs)])

    if official.get("compared") and qr_auth and qr_https and not official.get("core_mismatch") \
            and not failed:
        # Portal copy fetched, nothing contradicts it, but a core field of the upload was unreadable.
        return ("UNVERIFIED", 65,
                "The portal copy was fetched and nothing contradicts it, but some key fields on the "
                "uploaded image could not be read.", notes)

    if failed:
        return ("SUSPICIOUS", 40, "Printed details are inconsistent.", notes)

    if qr_auth and qr_https and not fields.get("roll_no"):
        notes.append("The printed roll number could not be read, so the QR cannot be tied to it.")
        return ("UNVERIFIED", 55,
                "Authentic NPTEL QR, but the roll number could not be read from the image. "
                "Open the QR link to confirm.", notes)

    if qr_auth and qr_https:
        notes.append("Portal lookup %s." % ("was inconclusive" if official.get("attempted")
                                             else "is not enabled"))
        return ("UNVERIFIED", 70,
                "Authentic NPTEL QR and consistent details, but the portal was not checked. "
                "Open the QR link to confirm.", notes)
    if qr_auth:
        return ("SUSPICIOUS", 50, "The QR uses plain HTTP.", notes)

    missing = [k for k in ("candidate_name", "roll_no") if not fields.get(k)]
    if missing:
        notes.append("Not read: %s." % ", ".join(missing))
        return ("SUSPICIOUS", 25, "No QR and key fields could not be read.", notes)
    return ("SUSPICIOUS", 35, "No readable QR code, so the certificate cannot be verified online.",
            notes)


class NPTELVerificationService(BaseVerificationService):

    doc_type = "nptel"

    def __init__(self):
        super().__init__()
        # NPTEL QR codes live on nptel.ac.in, not the government-board hosts.
        self.qr_engine = QREngine(allowed_domains=nptel_parser.NPTEL_DOMAINS)

    @staticmethod
    def lookup_enabled() -> bool:
        return os.environ.get("NPTEL_OFFICIAL_LOOKUP", "").strip().lower() == "yes"

    @staticmethod
    def portal_url_is_safe(url: Optional[str]) -> bool:
        """https only, nptel.ac.in / archive.nptel.ac.in or a subdomain of them,
        no user@, default port."""
        try:
            parsed = urlparse(url or "")
            host = (parsed.hostname or "").lower()
            return (parsed.scheme == "https" and parsed.username is None
                    and parsed.port in (None, 443)
                    and any(host == h or host.endswith("." + h) for h in _PORTAL_HOSTS))
        except ValueError:
            return False

    @staticmethod
    def gcs_pdf_redirect_is_safe(location: Optional[str], requested_url: str) -> bool:
        """A signed-PDF redirect target: https, no user@, port 443/None, host exactly
        storage.googleapis.com, a .pdf path in an NPTEL bucket folder (or signed by
        NPTEL's service account), and, when the requested link names a certificate
        id, the same id in the path."""
        try:
            parsed = urlparse(location or "")
            if not (parsed.scheme == "https" and parsed.username is None
                    and parsed.port in (None, 443)
                    and (parsed.hostname or "").lower() == _GCS_HOST):
                return False
            path = unquote(parsed.path)
            if not path.lower().endswith(".pdf"):
                return False
            credential = " ".join(parse_qs(parsed.query).get("X-Goog-Credential", []))
            if not (path.startswith(_GCS_PATH_PREFIXES) or _GCS_SERVICE_ACCOUNT in credential):
                return False
            wanted = _CERT_ID_RE.search(unquote(requested_url or ""))
            if wanted:
                tail = re.sub(r"^(NOC|NPTEL)", "", wanted.group(0), flags=re.I).lower()
                lowered = path.lower()
                if "noc" + tail not in lowered and "nptel" + tail not in lowered:
                    return False
            return True
        except ValueError:
            return False

    @staticmethod
    def _get_once(url: str):
        """One GET: no redirects, short timeouts, hard byte cap. Returns
        ("body", bytes), ("redirect", (status, location)) or ("error", reason)."""
        try:
            with requests.get(url, timeout=_LOOKUP_TIMEOUT, allow_redirects=False, stream=True,
                              headers={"User-Agent": "CertifyX-verifier",
                                       "Accept": "application/pdf,text/html"}) as response:
                if response.status_code in _REDIRECT_STATUSES:
                    return "redirect", (response.status_code, response.headers.get("Location"))
                if response.status_code != 200:
                    return "error", "Portal answered HTTP %d." % response.status_code
                declared = response.headers.get("Content-Length")
                if declared and declared.isdigit() and int(declared) > _MAX_PORTAL_BYTES:
                    return "error", "Portal file is too large."
                data = bytearray()
                for chunk in response.iter_content(65536):
                    data.extend(chunk)
                    if len(data) > _MAX_PORTAL_BYTES:
                        return "error", "Portal file is too large."
                return "body", bytes(data)
        except requests.RequestException as e:
            return "error", "Portal unreachable (%s)." % type(e).__name__

    def _fetch(self, url: str, allow_gcs_pdf_redirect: bool = False) -> Tuple[Optional[bytes], str]:
        """(body, "") or (None, reason). Redirects are never followed
        automatically. With allow_gcs_pdf_redirect, ONE 301/302/307/308 whose
        Location passes gcs_pdf_redirect_is_safe() is fetched, once, and a
        further redirect is rejected."""
        kind, value = self._get_once(url)
        if kind == "body":
            return value, ""
        if kind == "error":
            return None, value
        status, location = value
        if not allow_gcs_pdf_redirect:
            return None, "Portal answered HTTP %d." % status
        target = urljoin(url, location) if location else ""
        if not self.gcs_pdf_redirect_is_safe(target, url):
            return None, "Portal answered HTTP %d with a redirect that is not allowed (inconclusive)." % status
        kind, value = self._get_once(target)
        if kind == "body":
            return value, ""
        if kind == "redirect":
            return None, "Portal redirected more than once (inconclusive)."
        return None, value

    def _download_pdf(self, url: str) -> Tuple[Optional[bytes], str]:
        """(pdf bytes, "") or (None, reason). The QR link may serve the PDF
        directly, or an HTML wrapper with one <iframe> pointing at the PDF
        (archive.nptel.ac.in). The frame is followed once, only if it passes
        the same URL check, and a second HTML page is never followed."""
        body, reason = self._fetch(url)
        if body is None:
            return None, reason
        if body.startswith(b"%PDF"):
            return body, ""
        head = body[:2048].lstrip().lower()
        not_pdf = "Portal did not return a PDF (inconclusive)."
        if not (head.startswith(b"<!doctype") or b"<html" in head):
            return None, not_pdf
        frames = _IFRAME_RE.findall(body)
        if len(frames) != 1:
            return None, not_pdf
        target = urljoin(url, html.unescape(frames[0].decode("latin-1")).strip())
        if not self.portal_url_is_safe(target):
            return None, "Portal frame points outside NPTEL or is not https (inconclusive)."
        inner, reason = self._fetch(target, allow_gcs_pdf_redirect=True)
        if inner is None:
            return None, reason
        if inner.startswith(b"%PDF"):
            return inner, ""
        return None, "Portal frame did not return a PDF (inconclusive)."

    def _portal_fields(self, pdf: bytes) -> Tuple[Optional[Dict[str, Any]], str]:
        """Fields from the portal PDF: its text layer when present, else page 1 rendered + OCR."""
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(pdf))
            if reader.is_encrypted or not reader.pages:
                return None, "unavailable"
            text = reader.pages[0].extract_text() or ""
        except Exception as e:
            print("NPTEL PDF text failed:", type(e).__name__)
            text = ""
        if len(text.strip()) >= _MIN_PDF_TEXT_CHARS:
            fields = nptel_parser.parse(text, text)
            if fields.get("roll_no") or fields.get("candidate_name"):
                return fields, "pdf_text"
        try:
            from pdf2image import convert_from_bytes
            page = convert_from_bytes(pdf, dpi=150, first_page=1, last_page=1,
                                      poppler_path=os.environ.get("POPPLER_PATH"))[0]
            img = cv2.cvtColor(np.array(page), cv2.COLOR_RGB2BGR)
            fields = self.read_fields(img)
            fields.pop("raw_text", None)
            fields.pop("_looks_like_nptel", None)
            return fields, "pdf_ocr"
        except Exception as e:
            print("NPTEL PDF render failed:", type(e).__name__)
            return None, "unavailable"

    def _retry_awardee_name(self, img, portal_name: str) -> Optional[str]:
        """Targeted re-read of the awardee band (between "awarded to" and "for
        successfully completing") for when the full-page pass lost the name line,
        which Tesseract does when it merges the page's columns. Only a candidate
        that matches the portal's name is returned, so noise cannot become a name."""
        try:
            gray = cv2.cvtColor(self.ocr_engine._normalize_size(img), cv2.COLOR_BGR2GRAY)
            height, width = gray.shape
            words = self.ocr_engine.locate_words(gray, ("awarded", "successfully"))
            if "awarded" in words and "successfully" in words and words["successfully"][0] > words["awarded"][0]:
                top = words["awarded"][0] + words["awarded"][1] - 4
                bottom = words["successfully"][0] + 4
            else:  # anchors not found: the usual position of the name line
                top, bottom = int(height * 0.20), int(height * 0.36)
            if bottom - top < 20:
                return None
            band = gray[max(0, top):min(height, bottom), int(width * 0.18):int(width * 0.82)]
            for psm in (11, 4, 6, 7):  # sparse text first: it ignores the surrounding scripts
                for line in self.ocr_engine.read_crop(band, psm).splitlines():
                    candidate = nptel_parser._plausible_name(_clean(line))
                    if candidate and nptel_parser.name_match(candidate, portal_name)[0]:
                        return candidate
        except Exception as e:
            print("NPTEL awardee retry failed:", type(e).__name__)
        return None

    def lookup_official(self, qr: Dict[str, Any], uploaded: Dict[str, Any], image=None) -> Dict[str, Any]:
        """Opt-in (NPTEL_OFFICIAL_LOOKUP=yes). Downloads the PDF behind the QR
        link and compares it with what was read from the upload. `source` is
        pdf_text, pdf_ocr, unavailable or blocked. Never raises. The portal's
        real responses have not been tested live."""
        out: Dict[str, Any] = {"attempted": False, "source": "unavailable", "compared": False,
                               "matched": False, "score": 0, "checks": {}, "core_mismatch": [], "notes": [], "recovered": [],
                               "portal_fields": None, "error": None}
        if not self.lookup_enabled():
            out["error"] = "NPTEL portal lookup is not enabled."
            return out
        url = qr.get("data")
        if not (qr.get("domain_authenticity") and qr.get("is_secure")) or not self.portal_url_is_safe(url):
            out.update(source="blocked", error="The QR link is not a safe https nptel.ac.in address.")
            return out
        out["attempted"] = True
        pdf, reason = self._download_pdf(url)
        if pdf is None:
            out["error"] = reason
            return out
        portal, source = self._portal_fields(pdf)
        if portal is None:
            out["error"] = "Could not read the portal PDF."
            return out
        recovered: List[str] = []
        if image is not None and not uploaded.get("candidate_name") and portal.get("candidate_name"):
            name = self._retry_awardee_name(image, portal["candidate_name"])
            if name:
                uploaded["candidate_name"] = name
                recovered.append("candidate_name")
        cmp = nptel_parser.compare_with_portal(uploaded, portal)
        out.update(recovered=recovered, source=source, compared=True, score=cmp["score"], checks=cmp["checks"],
                   core_mismatch=cmp["core_mismatch"], notes=cmp["notes"], portal_fields=portal,
                   matched=bool(cmp["core_match"] and not cmp["any_mismatch"]))
        return out

    def read_fields(self, img) -> Dict[str, Any]:
        text = self.ocr_engine.read_text(img, psm=6)
        footer = self.ocr_engine.read_text(img, psm=6, region=_FOOTER_REGION, light_on_dark=True)
        fields = nptel_parser.parse(text, footer)
        if not (fields["candidate_name"] and fields["total_marks"] is not None):
            # sparse-text pass for layouts the block pass fragments
            fields = nptel_parser.parse(text + "\n" + self.ocr_engine.read_text(img, psm=11), footer)
        fields["raw_text"] = text
        fields["_looks_like_nptel"] = "NPTEL" in (text + footer).upper()
        return fields

    async def verify(self, file: UploadFile):
        try:
            img, is_pdf = await self.load_document(file)
            if img is None:
                raise HTTPException(status_code=400, detail="Invalid image.")

            img = self.preprocess_document(img, is_pdf)
            qr_results = self.extract_qr(img)
            fields = self.read_fields(img)
            looks_like_nptel = fields.pop("_looks_like_nptel")

            checks = nptel_parser.check_fields(fields, qr_results.get("data"))
            official = self.lookup_official(qr_results, fields, img)
            verdict, confidence, reason, explanation = decide(
                qr_results, fields, checks, official, looks_like_nptel)

            comparison = None
            official_data: Dict[str, Any] = {"error": official.get("error")}
            if official["compared"]:
                comparison = {"score": official["score"], "checks": official["checks"]}
                pf = official["portal_fields"] or {}
                official_data = {
                    "success": True,
                    "candidate_name": pf.get("candidate_name"),
                    "roll_no": pf.get("roll_no"),
                    "total_marks": ("%d%%" % pf["total_marks"]) if pf.get("total_marks") is not None else None,
                    "institution": pf.get("institution"),
                }
            display = self.build_display_metadata(official_data, dict(
                fields, total_marks=("%d%%" % fields["total_marks"]) if fields.get("total_marks") is not None else None))
            response = self.build_response(
                verdict, confidence, 0.0, 0.0, fields, display, qr_results,
                official_data, comparison, not official["compared"], None,
            )
            # No template or trained model exists for NPTEL: report "not analysed"
            # rather than a number that looks like a measurement.
            response["ai_match_score"] = None
            response["tamper_probability"] = None
            portal_view = {k: v for k, v in (official["portal_fields"] or {}).items() if k != "raw_text"}
            response["nptel_verification"] = {
                "fields": {k: v for k, v in fields.items() if k != "raw_text"},
                "checks": checks,
                "official_lookup": {k: official[k] for k in ("attempted", "matched", "error")},
                "official_comparison": {
                    "source": official["source"], "score": official["score"],
                    "checks": official["checks"], "core_mismatch": official["core_mismatch"],
                    "notes": official["notes"], "recovered": official["recovered"],
                    "portal_fields": portal_view, "error": official["error"],
                },
                "tamper_analysis": "not_available",
            }
            response["extracted_metadata"] = {k: v for k, v in fields.items() if k != "raw_text"}
            response["decision_reason"] = reason
            response["decision_explanation"] = explanation
            response["decision_details"] = {
                "qr_verified": bool(qr_results.get("domain_authenticity") and qr_results.get("is_secure")),
                "official_match": bool(official["matched"]),
                "failed_checks": [k for k, v in checks.items() if v is False],
            }
            print("=" * 60)
            print("DECISION ENGINE OUTPUT")
            print({"decision": verdict, "confidence": confidence, "reason": reason,
                   "explanation": explanation, "details": response["decision_details"]})
            print("=" * 60)
            return response

        except HTTPException:
            raise
        except Exception as e:
            import traceback
            traceback.print_exc()
            return self.build_error_response(e)
