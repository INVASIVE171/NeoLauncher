from __future__ import annotations

import os
import platform
import ssl
import urllib.request
from pathlib import Path
from typing import Optional


_INSTALLED = False


def get_windows_ssl_context() -> Optional[ssl.SSLContext]:
    """Build an SSLContext populated with Windows ROOT + CA trust stores."""
    if platform.system() != "Windows":
        return None
    try:
        ctx = ssl.create_default_context()
        for store_name in ("ROOT", "CA"):
            try:
                for cert_bytes, encoding, _trust in ssl.enum_certificates(store_name):
                    if encoding == "x509_asn":
                        try:
                            ctx.load_verify_locations(cadata=ssl.DER_cert_to_PEM_cert(cert_bytes))
                        except Exception:
                            pass
            except Exception:
                pass
        return ctx
    except Exception:
        return None


def _write_windows_ca_bundle() -> Optional[Path]:
    if platform.system() != "Windows":
        return None
    try:
        appdata = os.environ.get("APPDATA") or str(Path.home())
        bundle_path = Path(appdata) / ".tl-neo" / "win_ca_bundle.pem"
        bundle_path.parent.mkdir(parents=True, exist_ok=True)
        pem_chunks: list[str] = []
        for store_name in ("ROOT", "CA"):
            try:
                for cert_bytes, encoding, _trust in ssl.enum_certificates(store_name):
                    if encoding == "x509_asn":
                        try:
                            pem_chunks.append(ssl.DER_cert_to_PEM_cert(cert_bytes))
                        except Exception:
                            pass
            except Exception:
                pass
        if not pem_chunks:
            return None
        bundle_path.write_text("\n".join(pem_chunks), encoding="ascii")
        return bundle_path
    except Exception:
        return None


def install_windows_ssl_certs(force: bool = False) -> bool:
    """Install Windows system root certificates globally for urllib/ssl without disabling verification."""
    global _INSTALLED
    if _INSTALLED and not force:
        return True
    if platform.system() != "Windows":
        return False
    try:
        bundle = _write_windows_ca_bundle()
        if bundle and bundle.is_file():
            os.environ["SSL_CERT_FILE"] = str(bundle)
        ctx = get_windows_ssl_context()
        if ctx is not None:
            opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=ctx))
            urllib.request.install_opener(opener)
            _INSTALLED = True
            return True
    except Exception:
        pass
    return False
