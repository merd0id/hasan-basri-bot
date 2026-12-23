"""Discord kimliği yalnızca oturum açılırken okunur. Erişim anahtarı saklanmaz."""

from urllib.parse import urlencode

from aiohttp import ClientSession, ClientTimeout

API = "https://discord.com/api/v10"


# Discord giriş sayfasının adresini kurar. Yalnızca kimlik izni istenir ve state değeri dönen
# yanıtın aynı tarayıcıya ait olduğunu sınar.
# Çağıran: cogs.dashboard.Dashboard.begin_login, cogs.dashboard.Dashboard.api.
def authorize(client, redirect, state):
    """Durum değeriyle Discord yetkilendirme adresi oluştur."""
    return "https://discord.com/oauth2/authorize?" + urlencode(
        {
            "client_id": client,
            "redirect_uri": redirect,
            "state": state,
            "scope": "identify",
            "response_type": "code",
        }
    )


# Discord'dan dönen kodu kısa ömürlü anahtarla değiştirip hesap kimliğini okur. Anahtarı saklamadan
# bırakır, başarısızlıkta boş döner.
# Çağıran: cogs.dashboard.Dashboard.finish_login, cogs.dashboard.Dashboard.api.
async def identity(client, secret, redirect, code):
    """Yetkilendirme koduyla Discord hesap kimliğini al."""
    async with ClientSession(timeout=ClientTimeout(total=10)) as http:
        async with http.post(
            API + "/oauth2/token",
            data={
                "client_id": str(client),
                "client_secret": secret,
                "redirect_uri": redirect,
                "grant_type": "authorization_code",
                "code": code,
            },
            allow_redirects=False,
        ) as response:
            if response.status != 200:
                return None
            token = (await response.json())["access_token"]
        async with http.get(
            API + "/users/@me", headers={"Authorization": "Bearer " + token}, allow_redirects=False
        ) as response:
            if response.status == 200:
                return int((await response.json())["id"])
    return None
