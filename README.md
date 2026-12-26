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
| G'ildirak | keyingi sahifa, ovoz yoki yorug'lik |
| `Alt+strelka` | boshqa terminalga o'tish |
| `Alt+F` | terminalni kattalashtirish |
| `Alt+Z` | oddiy terminalga qaytish (daraxt orqada ishlab turadi) |
| `Alt+Q` | hammasini yopish |

## Xavfsizlik

- Daraxt ma'lumotlaringizni hech qayerga yubormaydi, faqat kompyuterning o'zidan o'qiydi.
- Root paroli faqat `sudo`ga beriladi, faylga yozilmaydi.

## Fayllar

| Fayl | Vazifasi |
|---|---|
| `src/daraxt` | oynalarni joylab ochadi (tmux) |
| `src/daraxt.py` | daraxtning o'zi |
| `src/kirish.py` | `-a34` kirish animatsiyasi |
| `src/tugmalar.py` | ildizdagi tugmalar |
| `src/ochish.py` | fayl va ilovalarni ochish |
| `src/ildiz.py` | root terminaliga kirish ekrani |

## Olib tashlash

```bash
./ochirish.sh
```

Loyiha Anthropic yoki Google bilan bog'liq emas.

## Litsenziya

[MIT](LICENSE): erkin foydalaning, o'zgartiring va tarqating.
