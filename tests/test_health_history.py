from services.health_history import GIB, chart, daily, forecast, meter, record


# Kaynak geçmişinin sınırlı tutulduğunu, disk tahminini ve günlük raporun bir kez üretildiğini
# sınar.
# Kullandığı: services.health_history.record, services.health_history.forecast,
# services.health_history.chart, services.health_history.daily, services.health_history.meter.
def test_history():
    s = {"unit": {"ActiveState": "active"}}
    for i in range(2017):
        now = i * 300
        s["sampled"] = now
        record(
            s, now, {"cpu": 10, "ram": 20, "disk": 50}, 100 * GIB - now * GIB // 86400, 120 * GIB
        )
        if i == 300:
            assert "bekleniyor" in forecast(s)
    assert len(chart(s)) == 288 and len(s["space"]) == 168
    assert "1024.0" in forecast(s)
    assert not daily(s, now + 5 * 3600)
    assert "CPU" in daily(s, now + 6 * 3600)
    assert not daily(s, now + 7 * 3600)
    record(s, now, {"cpu": 20, "ram": 40, "disk": 30}, GIB, 2 * GIB)
    assert len(chart(s)) == 1 and "bekleniyor" in forecast(s)
    assert meter(95, [80, 90]).startswith("🟥")
