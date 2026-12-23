"""Bağımlılık açıklarını yayından önce değerlendir.

pip-audit JSON çıktısını okur. Düzeltmesi çıkmış veya incelenmemiş her açık yayını durdurur.
"""

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("main.py", "cogs", "core", "database", "deploy", "services", "tools")

# Yalnızca düzeltmesi çıkmamış ve botun kullanmadığı bölümdeki açıkları ekle.
# unused: Açığın bulunduğu bölümün adı. Kodda geçmeye başlarsa istisna kendiliğinden düşer.
ACCEPTED = {
    "GHSA-rr9w-vmjp-9cg9": {
        "package": "pillow",
        "unused": "ImageMath",
        "reason": "Çökme yalnızca ImageMath bölme işlemlerinde oluşuyor.",
    },
}


# Riskli modül adının bot kodunda geçtiği ilk dosyayı bulur. Kullanılmaya başlanan modülün güvenlik
# istisnası böyle düşer.
# Çağıran: review.
def uses(name, root=ROOT):
    """Adın geçtiği ilk kaynak dosyayı bul. Yorumlar sayılmaz."""
    for source in SOURCES:
        path = root / source
        for file in [path] if path.is_file() else sorted(path.rglob("*.py")):
            for node in ast.walk(ast.parse(file.read_text(encoding="utf8"))):
                found = [getattr(node, "id", None), getattr(node, "attr", None)]
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = [getattr(node, "module", None) or "", *(a.name for a in node.names)]
                    found += [part for n in names for part in n.split(".")]
                    # from X import * hangi adların geldiğini gizler.
                    if "*" in found and names[0].split(".")[0] == "PIL":
                        return file.relative_to(root)
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    # Metinle içe aktarma da kullanım sayılır.
                    found += node.value.split(".") if file.name != "audit_deps.py" else []
                if name in found:
                    return file.relative_to(root)
    return None


# Paket açıklarını yayını durduranlar ve incelenmiş olanlar diye ayırır. Düzeltmesi çıkmış açığa
# istisna tanımaz.
# Çağıran: main.
# Kullandığı: uses.
def review(report, accepted=ACCEPTED, root=ROOT):
    """Yayını durduran ve bilinen açıkları ayrı listelerde döndür."""
    blocked, known = [], []
    if not report["dependencies"]:
        blocked.append("Denetlenecek paket bulunamadı.")
    for package in report["dependencies"]:
        name = package["name"]
        if package.get("skip_reason"):
            blocked.append(f"{name} denetlenemedi: {package['skip_reason']}")
        for vuln in package.get("vulns", []):
            title = f"{name} {package['version']} · {vuln['id']}"
            rule = next(
                (accepted[i] for i in (vuln["id"], *vuln["aliases"]) if i in accepted), None
            )
            if vuln["fix_versions"]:
                blocked.append(
                    f"{title}: düzeltme çıktı, güncelle: {', '.join(vuln['fix_versions'])}"
                )
            elif not rule or rule["package"] != name.lower():
                blocked.append(
                    f"{title}: düzeltme yok, tools/audit_deps.py içinde inceleme gerekiyor"
                )
            elif where := uses(rule["unused"], root):
                blocked.append(f"{title}: {rule['unused']} artık kullanılıyor ({where})")
            else:
                known.append(f"{title}: {rule['reason']} Bot {rule['unused']} kullanmıyor.")
    return blocked, known


# pip-audit raporunu okuyup sonucu Actions uyarısı ve çıkış kodu olarak verir.
# Çağıran: modül düzeyi.
# Kullandığı: review.
def main(path):
    blocked, known = review(json.loads(Path(path).read_text(encoding="utf8")))
    for line in known:
        print("::warning::Bilinen açık, düzeltme bekleniyor • " + line)
    for line in blocked:
        print("::error::" + line)
    print("Yayın durduruldu." if blocked else "Bağımlılık denetimi geçti.")
    return 1 if blocked else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
