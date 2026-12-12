"""رابط مشترک سرویس‌دهنده‌های API خارجی."""
from .arzdigital import fetch_content as fetch_arzdigital, test_connection as test_arzdigital
from .openweather import fetch_content as fetch_openweather, test_connection as test_openweather

async def fetch_provider_content(provider_id, menu_key):
    if provider_id == "arzdigital" and menu_key in {"rates_gold", "crypto_prices"}:
        return await fetch_arzdigital(menu_key)
    if provider_id == "openweather" and menu_key == "weather_status":
        return await fetch_openweather()
    raise ValueError("ترکیب سرویس و منو معتبر نیست.")

async def test_provider(provider_id, menu_key):
    if provider_id == "arzdigital" and menu_key in {"rates_gold", "crypto_prices"}:
        return await test_arzdigital(menu_key)
    if provider_id == "openweather" and menu_key == "weather_status":
        return await test_openweather()
    raise ValueError("ترکیب سرویس و منو معتبر نیست.")
