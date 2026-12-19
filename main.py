"""Hasan Basri Bot giriş noktası. Doğrudan çalıştırıldığında core.bot.run çağrılır."""

from core.bot import run

# Testler main modülünü içe aktardığında Discord bağlantısı açılmasın.
if __name__ == "__main__":
    run()
