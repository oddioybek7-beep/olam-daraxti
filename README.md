# 🌳 Olam daraxti

Linux terminali ichida o'sadigan **tirik daraxt**. Har bir yashil chiziq haqiqiy narsa: faylingiz, ilovangiz, paketingiz yoki ochiq terminalingiz.

*A living "world tree" for the Linux terminal: every branch is a real file, app, package or process. Python standard library + tmux, no other Python packages. The interface is in Uzbek.*

![Kirish animatsiyasi](rasmlar/kirish.gif) ![Daraxt](rasmlar/daraxt.png)

## Nimasi bor

- **O'rtada daraxt**, chapda oddiy va root terminal, o'ngda Claude va Gemini (`agy`) terminallari.
- **Kirish animatsiyasi:** daraxt shu terminalning o'zida ildizdan o'sib chiqadi, keyin oynalar ikki yonga ochiladi.
- **Yumshoq nur va qutb shafag'i** daraxt ortida sekin jilolanadi.
- **Shoxlar ma'lumotga qarab o'sadi:** yangi fayl yaratilsa, yangi novda chiqadi.
- **Bosilsa ochiladi:** rasm, video, hujjat va ilovalar o'z dasturida ochiladi. Skript va dastur *fayllari* hech qachon ishga tushirilmaydi, faqat ko'rsatiladi.
- **Tugmalar ildizlarda:** Wi-Fi, Bluetooth, ovoz, mikrofon, yorug'lik, tungi nur, quvvat, qulflash, o'chirish.
- **Internet ulanganda** daraxt bo'ylab to'lqin o'tadi.
- **Hisobsiz VPN** (ixtiyoriy): bitta yoki **uchtasi ustma-ust**, signal qaysi davlatdan kelayotgani globusda ko'rinadi.

## O'rnatish

Kerak: Debian oilasidagi Linux (Kali'da sinalgan), GNOME, `tmux`, `python3`.

```bash
sudo apt install git tmux python3 gnome-terminal libglib2.0-bin
git clone https://github.com/oddioybek7-beep/olam-daraxti.git
cd olam-daraxti
./ornatish.sh
```

Yangi terminal ochib yozing:

```bash
-a34
```

GNOME Terminal'da oyna o'zi to'liq ekranga o'tadi, chiqqaningizda asliga qaytadi. Animatsiyani istalgan tugma bilan o'tkazib yuborasiz.

`claude` va `agy` o'rnatilmagan bo'lsa, o'ng tomonda oddiy terminal qoladi.

## Boshqarish

| Tugma | Vazifasi |
|---|---|
| Sichqoncha | bo'limni, faylni yoki ilovani ochadi |
| Tanani bosish | orqaga |
| G'ildirak | keyingi sahifa, ovoz, yorug'lik yoki VPN turi |
| `Alt+strelka` | boshqa terminalga o'tish |
| `Alt+F` | terminalni kattalashtirish |
| `Alt+Z` | oddiy terminalga qaytish (daraxt orqada ishlab turadi) |
| `Alt+Q` | hammasini yopish |
| `Ctrl+Shift+Bo'sh joy` | VPN tugmasini ko'rsatish yoki yashirish |

## VPN (ixtiyoriy)

![Uchta VPN](rasmlar/uch-vpn.png)

**Kompyuter → 1. WARP → 2. Riseup → 3. Tor → internet**

Faqat 64 bitli (x86_64) kompyuterlar uchun:

```bash
./vpn/tayyorlash.sh                      # yuklaydi, sha256 bilan tekshiradi, sizga yangi kalit yaratadi
sudo bash vpn/install.sh "$(id -un)"     # tizimga o'rnatadi
```

Turlar: 3 VPN ustma-ust, Riseup (Fransiya, Niderlandiya, Kanada, AQSH), Tor, WARP, avtomatik.

GNOME panelidagi tugma ham kerak bo'lsa:

```bash
mkdir -p ~/.local/share/gnome-shell/extensions/vpn-panel@local
cp vpn/extension/* ~/.local/share/gnome-shell/extensions/vpn-panel@local/
# tizimdan chiqib qayta kiring, keyin:
gnome-extensions enable vpn-panel@local
```

### ⚠️ Bilib qo'ying

- **Internetni to'xtatib turuvchi himoya (kill switch) yo'q:** VPN uzilsa, haqiqiy manzilingiz ko'rinishi mumkin.
- WARP davlatingizni yashirmaydi. Uch qavatli rejim sekin, ba'zi saytlar Tor'ni bloklaydi.
- Bu havaskor loyiha, mustaqil xavfsizlik tekshiruvidan o'tmagan. Hayotingiz yoki erkinligingiz maxfiylikka bog'liq bo'lsa, [Tor Browser](https://www.torproject.org/) ishlating.
- Riseup ko'ngillilar xayriyasi bilan ishlaydi: foydalansangiz, [yordam bering](https://riseup.net/donate).

## Xavfsizlik

- Daraxt ma'lumotlaringizni hech qayerga yubormaydi, faqat kompyuterning o'zidan o'qiydi.
- Root paroli faqat `sudo`ga beriladi, faylga yozilmaydi.
- VPN kalitlari `vpn/secrets/` ichida o'zingizda yaratiladi va `.gitignore` tufayli GitHub'ga chiqmaydi. Bu papkani hech kimga bermang.

## Fayllar

| Fayl | Vazifasi |
|---|---|
| `src/daraxt` | oynalarni joylab ochadi (tmux) |
| `src/daraxt.py` | daraxtning o'zi |
| `src/kirish.py` | `-a34` kirish animatsiyasi |
| `src/tugmalar.py` | ildizdagi tugmalar |
| `src/globus.py` | VPN globusi |
| `src/ochish.py` | fayl va ilovalarni ochish |
| `src/ildiz.py` | root terminaliga kirish ekrani |
| `vpn/` | VPN xizmati, testlari va GNOME tugmasi |

Testlar: `python3 vpn/tests/test_vpnpanel.py`

## Olib tashlash

```bash
./ochirish.sh
sudo bash vpn/uninstall.sh     # VPN o'rnatilgan bo'lsa
```

## Foydalanilgan loyihalar

[usque](https://github.com/Diniboy1123/usque), [sing-box](https://github.com/SagerNet/sing-box), [Tor](https://www.torproject.org/), [OpenVPN](https://openvpn.net/), [Riseup](https://riseup.net/vpn). Ular bu loyihaga qo'shib tarqatilmaydi, o'rnatishda rasmiy manbadan yuklanadi. Loyiha ularning hech biri, Cloudflare, Anthropic yoki Google bilan bog'liq emas.

## Litsenziya

[MIT](LICENSE): erkin foydalaning, o'zgartiring va tarqating.
