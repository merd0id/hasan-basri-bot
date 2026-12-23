from tools.audit_deps import ACCEPTED, review, uses

ID = "GHSA-rr9w-vmjp-9cg9"


# Tek Pillow açığı içeren örnek denetim raporu kurar.
# Çağıran: test_accepted_only_while_unfixed, test_usage_revokes_exception.
def report(**change):
    vuln = {"id": ID, "aliases": [], "fix_versions": [], **change}
    return {"dependencies": [{"name": "pillow", "version": "13.0.0", "vulns": [vuln]}]}


# İstisnanın yalnızca düzeltmesi çıkmamış, incelenmiş açık için geçerli olduğunu sınar.
# Kullandığı: tools.audit_deps.review, report.
def test_accepted_only_while_unfixed():
    assert review(report())[0] == [] and len(review(report())[1]) == 1
    assert not review(report(id="CVE-1", aliases=[ID]))[0]
    assert "13.0.1" in review(report(fix_versions=["13.0.1"]))[0][0]
    assert review(report(id="GHSA-yeni"))[0]
    other = report()
    other["dependencies"][0]["name"] = "aiohttp"
    assert review(other)[0]


# Boş veya paket atlayan denetimin yayını durdurduğunu doğrular.
# Kullandığı: tools.audit_deps.review.
def test_incomplete_audit_blocks():
    assert review({"dependencies": []})[0]
    assert review({"dependencies": [{"name": "x", "skip_reason": "bulunamadı"}]})[0]


# Riskli modül farklı yollarla içe aktarılsa da istisnanın düştüğünü sınar.
# Kullandığı: tools.audit_deps.uses, tools.audit_deps.review, report.
def test_usage_revokes_exception(tmp_path):
    source = tmp_path / "main.py"
    for text in (
        "from PIL import ImageMath",
        "import PIL.ImageMath as m",
        "from PIL.ImageMath import lambda_eval",
        "import PIL\nPIL.ImageMath.lambda_eval",
        "from PIL import *",
        "__import__('PIL.ImageMath')",
    ):
        source.write_text(text)
        assert uses("ImageMath", tmp_path), text
        assert review(report(), root=tmp_path)[0]
    source.write_text("from PIL import Image  # ImageMath")
    assert not uses("ImageMath", tmp_path)


# Botun bugünkü kodunun istisna tanınan modülleri kullanmadığını doğrular.
# Kullandığı: tools.audit_deps.uses.
def test_current_code():
    assert not any(uses(rule["unused"]) for rule in ACCEPTED.values())
