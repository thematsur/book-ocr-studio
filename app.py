#!/usr/bin/env python3
"""Book OCR Studio 1.0.4 — desktop editor for local book OCR."""
from __future__ import annotations
import json, os, platform, queue, re, threading, sys, traceback, time, webbrowser, locale as system_locale
from pathlib import Path
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from PIL import Image,ImageTk
from diagnostics import export_diagnostic
from layout_ocr import render_region
import updater
from ocr_core import VERSION,Project,render,installed_languages,Cancelled,atomic_json,LANGUAGES,closest_leaf,needs_review,progress_estimate
from export_docx import export,export_txt,paragraph_records
from layout_ocr import zone

ROOT=Path(__file__).resolve().parent
CONFIG=Path.home()/"Library"/"Application Support"/"Book OCR Studio"/"settings.json"
# English, Azerbaijani, Turkish, Russian.
LABELS={
"open":("Open PDF","PDF aç","PDF aç","Открыть PDF"),
"start":("Recognize book","Kitabı tanı","Kitabı tanı","Распознать книгу"),
"pageocr":("Recognize page","Səhifəni tanı","Sayfayı tanı","Распознать лист"),
"pause":("Stop","Dayandır","Durdur","Остановить"),
"docx":("Export Word","Word ixracı","Word'a aktar","Экспорт Word"),
"txt":("Export text","Mətni ixrac et","Metni aktar","Экспорт TXT"),
"save":("Save edits","Düzəlişləri saxla","Düzenlemeleri kaydet","Сохранить правки"),
"link":("Link note","Haşiyəni bağla","Dipnotu bağla","Привязать сноску"),
"link_hint":("Choose note number; the reference is inserted at the text cursor.","Haşiyə nömrəsini seçin; istinad mətn kursoruna əlavə ediləcək.","Dipnot numarası seçin; imlece referans eklenecek.","Выберите номер сноски. Ссылка будет вставлена в позицию курсора в тексте."),
"lang":("Book language","Kitabın dili","Kitabın dili","Язык книги"),
"layout":("Pages","Səhifələr","Sayfalar","Страницы"),
"auto":("Auto split","Avtomatik","Otomatik","Авто"),
"single":("Single","Tək səhifə","Tek sayfa","Одинарные"),
"spread":("Spread","Qoşa səhifə","Çift sayfa","Развороты"),
"quality":("Resolution","Keyfiyyət","Çözünürlük","Разрешение"),
"enhance":("Improve scan","Skanı yaxşılaşdır","Taramayı iyileştir","Улучшить скан"),
"columns":("Layout","Mətn quruluşu","Metin düzeni","Разметка"),
"autocol":("Auto","Avtomatik","Otomatik","Авто"),
"onecol":("One column","Bir sütun","Tek sütun","Одна колонка"),
"pagecount":("Book leaves","Kitab vərəqləri","Kitap sayfaları","Листы книги"),
"original":("Original scan","Orijinal skan","Orijinal tarama","Исходный скан"),
"recognized":("Recognized text","Tanınmış mətn","Tanınan metin","Распознанный текст"),
"notes":("Footnotes — number | text","Haşiyələr — nömrə | mətn","Dipnotlar — numara | metin","Сноски — номер | текст"),
"hint":("Use [fn:1] in the text to link note 1.","1 nömrəli haşiyə üçün mətndə [fn:1] yazın.","1 numaralı dipnot için metne [fn:1] yazın.","Для привязки сноски 1 вставьте [fn:1] в текст."),
"ready":("Ready. Open a PDF.","Hazır. PDF açın.","Hazır. PDF açın.","Готово. Откройте PDF."),
"loading":("Loading…","Yüklənir…","Yükleniyor…","Загрузка…"),
"working":("Recognizing…","Tanıma gedir…","Tanınıyor…","Распознавание…"),
"stopping":("Stopping…","Dayandırılır…","Durduruluyor…","Остановка…"),
"done":("Processed","Hazır","Hazır","Обработано"),
"pending":("Pending","Gözləyir","Bekliyor","Ожидает"),
"review":("Review","Yoxlama","Kontrol","Проверить"),
"noocr":("This leaf has not been recognized.","Bu vərəq hələ tanınmayıb.","Bu sayfa henüz tanınmadı.","Этот лист ещё не распознан."),
"no_file":("Open a PDF first.","Əvvəlcə PDF açın.","Önce PDF açın.","Сначала откройте PDF."),
"saved":("Page edits saved.","Düzəlişlər saxlanıldı.","Düzenlemeler kaydedildi.","Правки сохранены."),
"language_missing":("OCR language not installed. See Help → Setup.","OCR dili quraşdırılmayıb. Kömək → Quraşdırma.","OCR dili kurulu değil. Yardım → Kurulum.","Язык OCR не установлен. См. Справка → Установка."),
"error":("Error","Xəta","Hata","Ошибка"),
"format":("Word settings","Word parametrləri","Word ayarları","Настройки Word"),
"font":("Font","Şrift","Yazı tipi","Шрифт"),
"body_size":("Text size","Mətn ölçüsü","Metin boyutu","Размер текста"),
"heading_size":("Heading size","Başlıq ölçüsü","Başlık boyutu","Размер заголовков"),
"paper":("Paper","Kağız","Kağıt","Бумага"),
"breaks":("Keep scan page breaks","Vərəq keçidlərini saxla","Sayfa sonlarını koru","Разрывы по листам скана"),
"export":("Export","İxrac et","Aktar","Экспорт"),
"cancel":("Cancel","Ləğv et","İptal","Отмена"),
"partial":("Some pages are not recognized. Export a partial document with explicit missing-page labels?","Bəzi səhifələr tanınmayıb. Çatışmayan səhifələri qeyd etməklə natamam sənəd ixrac edilsin?","Bazı sayfalar tanınmadı. Eksik sayfalar işaretlenerek kısmi belge aktarılsın mı?","Не все страницы распознаны. Экспортировать неполный документ с явными отметками пропусков?"),
"exported":("Export complete","İxrac hazırdır","Aktarım tamamlandı","Экспорт завершён"),
"linked":("Linked Word footnotes","Əlaqələndirilmiş Word haşiyələri","Bağlı Word dipnotları","Связанные сноски Word"),
"unlinked":("Notes requiring review","Yoxlanmalı haşiyələr","Kontrol gereken dipnotlar","Сноски для проверки"),
"help":("Help","Kömək","Yardım","Справка"),
"setup":("Setup / OCR languages","Quraşdırma / OCR dilləri","Kurulum / OCR dilleri","Установка / языки OCR"),
"howto":("Guide","Təlimat","Kılavuz","Инструкция"),
"interface":("Interface","İnterfeys","Arayüz","Интерфейс"),
"file":("File","Fayl","Dosya","Файл"),
"quit":("Quit","Çıxış","Çıkış","Выход"),
"prev":("Previous","Əvvəlki","Önceki","Предыдущий"),
"next":("Next","Növbəti","Sonraki","Следующий"),
"all":("All pages","Bütün səhifələr","Tüm sayfalar","Все страницы"),
"filter":("Needs review","Yoxlanmalı","Kontrol gerekli","Требуют проверки"),
"missing":("Not recognized","Tanınmayıb","Tanınmadı","Не распознаны"),
"replace":("This page is already recognized. Replace its current text and notes?","Bu səhifə tanınıb. Cari mətn və haşiyələr əvəz edilsin?","Bu sayfa tanındı. Mevcut metin ve dipnotlar değiştirilsin mi?","Этот лист уже распознан. Заменить текущий текст и сноски?"),
"duplicate":("Notes must use unique numbers: 1 | text","Haşiyə nömrələri unikal olmalıdır: 1 | mətn","Dipnot numaraları benzersiz olmalıdır: 1 | metin","У сносок должны быть уникальные номера: 1 | текст"),
"manual":("Edit the recognized text, then save. To add a note, enter number | text in the footnotes area and insert [fn:number] at the reference position. Separate notes with new lines. Only clearly linked notes become real Word footnotes; unlinked notes are preserved in the body and listed in the report.","Mətni düzəldib saxlayın. Haşiyə üçün nömrə | mətn yazın və mətndə [fn:nömrə] əlavə edin. Hər haşiyə ayrı sətirdə. Əlaqəsiz haşiyələr mətndə saxlanılır.","Metni düzenleyip kaydedin. Dipnot için numara | metin yazın, metne [fn:numara] ekleyin. Her dipnot ayrı satırda. Bağlanmayan dipnotlar metinde korunur.","Исправьте текст и сохраните. Для сноски напишите номер | текст отдельной строкой, а в месте ссылки вставьте [fn:номер]. Только связанные сноски создаются как настоящие сноски Word; остальные сохраняются в тексте и отчёте."),
"setup_msg":("Install Tesseract and language packs. On macOS use the included Install-dependencies.command in the download folder. No API key is needed.","Tesseract və dil paketlərini quraşdırın. macOS üçün yüklənmiş qovluqdakı Install-dependencies.command faylını açın. API açarı lazım deyil.","Tesseract ve dil paketlerini kurun. macOS için indirilen klasördeki Install-dependencies.command dosyasını açın. API anahtarı gerekmez.","Установите Tesseract и языковые пакеты. На macOS откройте Install-dependencies.command из скачанной папки. API-ключ не нужен."),
"zoom":("Zoom","Miqyas","Yakınlaştır","Масштаб"),
"not_saved":("Unable to save current edits. Check the footnote format.","Düzəlişlər saxlanmadı. Haşiyə formatını yoxlayın.","Düzenlemeler kaydedilmedi. Dipnot biçimini kontrol edin.","Не удалось сохранить правки. Проверьте формат сносок."),
"options":("Apply OCR settings","OCR ayarlarını tətbiq et","OCR ayarlarını uygula","Применить настройки OCR"),
"settings_changed":("Settings changed. Apply them to open a separate cached project.","Ayarlar dəyişdi. Ayrı layihə açmaq üçün tətbiq edin.","Ayarlar değişti. Ayrı proje için uygulayın.","Настройки изменены. Примените их, чтобы открыть отдельный проект."),
}
LABELS.update({'zones': ('Areas', 'Sahələr', 'Alanlar', 'Области'), 'view_zone': ('View', 'Baxış', 'Görünüm', 'Просмотр'), 'text_zone': ('Text', 'Mətn', 'Metin', 'Текст'), 'note_zone': ('Footnote', 'Haşiyə', 'Dipnot', 'Сноска'), 'image_zone': ('Image', 'Şəkil', 'Görsel', 'Рисунок'), 'ignore_zone': ('Exclude', 'İstisna', 'Hariç tut', 'Исключить'), 'undo_zone': ('Undo area', 'Sahəni geri al', 'Alanı geri al', 'Убрать область'), 'reset_zone': ('Auto areas', 'Avto sahələr', 'Oto alanlar', 'Автообласти'), 'area_saved': ('Areas saved. Recognize this page again.', 'Sahələr saxlanıldı. Səhifəni yenidən tanıyın.', 'Alanlar kaydedildi. Sayfayı yeniden tanıyın.', 'Области сохранены. Распознайте лист заново.'), 'area_tip': ('Choose an area type and drag on the scan. Text areas are read in creation order.', 'Sahə növünü seçib skanda çəkin. Mətn sahələri yaradılma sırası ilə oxunur.', 'Alan türünü seçip taramada çizin. Metin alanları oluşturma sırasıyla okunur.', 'Выберите тип и выделите область мышью. Текстовые области читаются в порядке добавления.')})
LABELS.update({'arabic': ('Arabic (AZ/TR auto)', 'Ərəb dili (AZ/TR avto)', 'Arapça (AZ/TR otomatik)', 'Арабский (AZ/TR авто)'), 'arabic_missing': ('Arabic pack missing. Run Install-Arabic.command once.', 'Ərəb dili paketi yoxdur. Install-Arabic.command faylını bir dəfə açın.', 'Arapça paketi eksik. Install-Arabic.command dosyasını bir kez çalıştırın.', 'Нет арабского языкового пакета. Запустите Install-Arabic.command один раз.'), 'table_zone': ('Table', 'Cədvəl', 'Tablo', 'Таблица'), 'para_format': ('Paragraph', 'Abzas', 'Paragraf', 'Абзац'), 'normal_style': ('Body', 'Əsas mətn', 'Gövde', 'Основной текст'), 'heading_style': ('Heading', 'Başlıq', 'Başlık', 'Заголовок'), 'subheading_style': ('Subheading', 'Alt başlıq', 'Alt başlık', 'Подзаголовок'), 'verse_style': ('Verse', 'Şeir', 'Şiir', 'Стихи'), 'quote_style': ('Quote', 'Sitat', 'Alıntı', 'Цитата'), 'list_style': ('List', 'Siyahı', 'Liste', 'Список'), 'left_align': ('Left', 'Sol', 'Sol', 'Слева'), 'right_align': ('Right', 'Sağ', 'Sağ', 'Справа'), 'center_align': ('Center', 'Mərkəz', 'Orta', 'По центру'), 'justify_align': ('Justify', 'Eninə', 'İki yana', 'По ширине'), 'bold': ('Bold', 'Qalın', 'Kalın', 'Жирный'), 'italic': ('Italic', 'Kursiv', 'İtalik', 'Курсив'), 'underline': ('Underline', 'Altıxətli', 'Altı çizili', 'Подчёркнутый'), 'rtl': ('Right to left', 'Sağdan sola', 'Sağdan sola', 'Справа налево'), 'indent': ('First line indent', 'Abzas girintisi', 'İlk satır girintisi', 'Красная строка'), 'format_hint': ('Place the text cursor in a paragraph, then choose its style.', 'Mətn kursorunu abzasda yerləşdirin və üslubu seçin.', 'İmleci paragrafa yerleştirip biçimini seçin.', 'Поставьте курсор в абзац и выберите оформление.')})
LABELS.update({
"arabic_zone":("Arabic text","Ərəb mətni","Arapça metin","Арабский текст"),
"diagnostic":("OCR diagnostics","OCR diaqnostikası","OCR tanılama","Диагностика OCR"),
"diagnostic_hint":("Create a local ZIP with original scans, OCR text and regions. Nothing is uploaded. Choose a maximum number of recognized pages.","Orijinal skanlar, mətn və sahələr olan yerli ZIP yaradılır. Heç nə göndərilmir. Tanınmış vərəqlərin maksimum sayını seçin.","Orijinal taramalar, metin ve alanlarla yerel ZIP oluşturulur. Hiçbir şey gönderilmez. Tanınan sayfa sayısını seçin.","Создать локальный ZIP с оригиналами, текстом и областями. Ничего не отправляется. Выберите максимальное число распознанных листов."),
"diagnostic_priority":("Prioritize pages with warnings","Əvvəlcə xəbərdarlıqlı vərəqlər","Önce uyarılı sayfalar","Сначала листы с предупреждениями"),
"recovery":("Review fragments","Fraqmentləri yoxla","Parçaları kontrol et","Проверка фрагментов"),
"recovery_empty":("No unassigned fragments on recognized pages.","Tanınmış vərəqlərdə yerləşdirilməmiş fraqment yoxdur.","Tanınan sayfalarda yerleştirilmemiş parça yok.","На распознанных листах нет нераспределённых фрагментов."),
"jump":("Go to page","Vərəqə keç","Sayfaya git","Перейти к листу"),
"assign_note":("Assign as note #","Haşiyə nömrəsi ilə bağla","Dipnot numarası ata","Назначить сноской №"),
"recovery_hint":("Edit the fragment or assign a note number; then link its reference in the text. Original scans remain unchanged.","Fraqmenti redaktə edin və ya haşiyə nömrəsi verin; sonra mətndə istinadı bağlayın. Orijinal skan dəyişmir.","Parçayı düzenleyin veya dipnot numarası atayın; sonra metindeki başvuruyu bağlayın. Orijinal tarama değişmez.","Исправьте фрагмент или назначьте номер сноски, затем привяжите ссылку в тексте. Исходный скан не меняется."),
"updates":("Check for updates","Yeniləmələri yoxla","Güncellemeleri kontrol et","Проверить обновления"),
"latest":("You have the latest release.","Ən son versiya quraşdırılıb.","En son sürüm yüklü.","Установлена последняя версия."),
"update_available":("New release: ","Yeni versiya: ","Yeni sürüm: ","Новая версия: "),
"update_confirm":("Download, verify and install? The app will restart. Projects and settings stay on disk.","Endirilsin, yoxlanılsın və quraşdırılsın? Proqram yenidən açılacaq. Layihələr və ayarlar saxlanır.","İndirilsin, doğrulansın ve kurulsun mu? Uygulama yeniden başlatılacak. Projeler ve ayarlar korunur.","Скачать, проверить и установить? Программа перезапустится, проекты и настройки сохранятся."),
"update_install":("Installing update…","Yenilənir…","Güncelleniyor…","Установка обновления…"),
"update_manual":("If automatic installation fails, use the official GitHub release ZIP.","Avtomatik quraşdırma alınmasa, rəsmi GitHub ZIP faylını istifadə edin.","Otomatik kurulum başarısızsa resmi GitHub ZIP dosyasını kullanın.","Если автоустановка не удалась, скачайте ZIP из официального релиза GitHub."),
"all_pages":("All recognized pages","Bütün tanınmış vərəqlər","Tüm tanınan sayfalar","Все распознанные листы"),
})
LABELS.update({
"elapsed":("Elapsed","Keçən vaxt","Geçen süre","Прошло"),
"remaining":("Remaining (est.)","Qalan vaxt (təxmini)","Kalan süre (tahmini)","Осталось (примерно)"),
"calculating":("Calculating…","Hesablanır…","Hesaplanıyor…","Расчёт…"),
"stopped":("Stopped","Dayandırıldı","Durduruldu","Остановлено"),
"run_page":("Leaf","Vərəq","Sayfa","Лист"),
"run_error":("Recognition interrupted","Tanıma dayandı","Tanıma kesildi","Распознавание прервано"),
})
LABELS.update({
"settings":("Settings","Ayarlar","Ayarlar","Настройки"),
"ocr_settings":("Recognition settings","Tanıma ayarları","Tanıma ayarları","Настройки распознавания"),
"export_menu":("Export…","İxrac…","Aktar…","Экспорт…"),
"edit":("Edit","Redaktə","Düzen","Правка"),
"ocr":("Recognition","Tanıma","Tanıma","Распознавание"),
"view":("View","Görünüş","Görünüm","Вид"),
"review_menu":("Review","Yoxlama","Kontrol","Проверка"),
"close_book":("Close book","Kitabı bağla","Kitabı kapat","Закрыть книгу"),
"undo":("Undo","Geri al","Geri al","Отменить"),
"redo":("Redo","Təkrarla","Yinele","Повторить"),
"cut":("Cut","Kəs","Kes","Вырезать"),
"copy":("Copy","Kopyala","Kopyala","Копировать"),
"paste":("Paste","Yapışdır","Yapıştır","Вставить"),
"select_all":("Select all","Hamısını seç","Tümünü seç","Выделить всё"),
"fit":("Fit width","Enə uyğun","Genişliğe sığdır","По ширине"),
"zoom_in":("Zoom in","Böyüt","Yakınlaştır","Увеличить"),
"zoom_out":("Zoom out","Kiçilt","Uzaklaştır","Уменьшить"),
"show_regions":("Show recognition areas","Tanıma sahələrini göstər","Tanıma alanlarını göster","Показать области"),
"more":("Actions…","Əməliyyatlar…","İşlemler…","Действия…"),
"area_menu":("Areas…","Sahələr…","Alanlar…","Области…"),
"state":("Status","Vəziyyət","Durum","Статус"),
"details":("Page details","Vərəq məlumatı","Sayfa ayrıntıları","Сведения о листе"),
"no_book":("No book open","Kitab açılmayıb","Kitap açık değil","Книга не открыта"),
"welcome":("Open a scanned PDF to begin.","Başlamaq üçün skan edilmiş PDF açın.","Başlamak için taranmış bir PDF açın.","Откройте сканированный PDF."),
"page_wait":("Recognize this leaf to edit its text.","Mətni redaktə etmək üçün vərəqi tanıyın.","Metni düzenlemek için sayfayı tanıyın.","Распознайте лист, чтобы редактировать текст."),
"save_short":("Save","Saxla","Kaydet","Сохранить"),
"link_short":("Link note","Haşiyəni bağla","Dipnot bağla","Связать сноску"),
"apply":("Apply","Tətbiq et","Uygula","Применить"),
"settings_tip":("Changed recognition settings open a separate cache. Previous recognized pages and edits are retained.","Tanıma ayarları dəyişilərsə yeni keş açılır. Əvvəlki tanınmış vərəqlər və düzəlişlər saxlanır.","Tanıma ayarları değişirse ayrı önbellek açılır. Önceki sayfalar ve düzenlemeler korunur.","Изменение настроек OCR открывает отдельный кэш. Прежние страницы и правки сохраняются."),
"interface_language":("Interface language","İnterfeys dili","Arayüz dili","Язык интерфейса"),
"word_defaults":("Word export","Word ixracı","Word aktarımı","Экспорт Word"),
"auto_updates":("Check for updates at startup","Başlanğıcda yeniləmələri yoxla","Başlangıçta güncellemeleri kontrol et","Проверять обновления при запуске"),
"github":("Project on GitHub","GitHub-da layihə","GitHub'da proje","Проект на GitHub"),
"about":("About Book OCR Studio","Book OCR Studio haqqında","Book OCR Studio hakkında","О Book OCR Studio"),
"page_numbers":("Page numbers","Səhifə nömrələri","Sayfa numaraları","Номера страниц"),
"unsaved":("Unsaved edits","Saxlanmamış düzəlişlər","Kaydedilmemiş düzenlemeler","Несохранённые правки"),
"settings_summary":("OCR:","OCR:","OCR:","OCR:"),
"update_checking":("Checking for updates…","Yeniləmələr yoxlanır…","Güncellemeler kontrol ediliyor…","Проверка обновлений…"),
"scan_zoom":("Fit","Enə uyğun","Sığdır","По ширине"),
"ocr_word":("Word (.docx)","Word (.docx)","Word (.docx)","Word (.docx)"),
"ocr_text":("Text (.txt)","Mətn (.txt)","Metin (.txt)","Текст (.txt)"),
"busy_wait":("Finishing current task…","Cari iş tamamlanır…","Geçerli işlem tamamlanıyor…","Завершение текущей задачи…"),
"status_saved":("Saved","Saxlanıldı","Kaydedildi","Сохранено"),
"notes_short":("Footnotes","Haşiyələr","Dipnotlar","Сноски"),
"setup_required":("Recognition languages","Tanıma dilləri","Tanıma dilleri","Языки распознавания"),
"completed":("Completed","Hazır","Tamamlandı","Готово"),
"recent":("Recent books","Son kitablar","Son kitaplar","Недавние книги"),
"no_recent":("No recent books","Son kitab yoxdur","Son kitap yok","Нет недавних книг"),
"recent_missing":("This PDF no longer exists at its saved location.","PDF saxlanmış ünvanda yoxdur.","PDF kayıtlı konumunda yok.","PDF больше нет по сохранённому пути."),
"select_page":("Page","Vərəq","Sayfa","Лист"),
"start_short":("Recognize book","Kitabı tanı","Kitabı tanı","Распознать книгу"),
"page_short":("Recognize leaf","Vərəqi tanı","Sayfayı tanı","Распознать лист"),
"stop_short":("Stop","Dayandır","Durdur","Стоп"),
})
LANG_NAMES={"aze":"Azərbaycanca (latın)","aze_cyrl":"Azərbaycanca (kiril)","tur":"Türkçe","eng":"English","rus":"Русский","ara":"العربية"}
UI_NAMES=("English","Azərbaycanca","Türkçe","Русский")

def default_locale():
    try:
        code=(system_locale.getlocale()[0] or "").lower().split("_")[0]
        return {"az":1,"tr":2,"ru":3}.get(code,0)
    except (ValueError,TypeError):return 0

def read_config():
    try:
        value=json.loads(CONFIG.read_text(encoding="utf-8"));return value if isinstance(value,dict) else {}
    except Exception: return {}

class App(tk.Tk):
    def __init__(self):
        super().__init__(); self.cfg=read_config(); self.locale=max(0,min(3,int(self.cfg.get("locale",default_locale()))))
        self.title("Book OCR Studio "+VERSION); self.geometry(f"{min(1240,self.winfo_screenwidth()-30)}x{min(710,self.winfo_screenheight()-85)}"); self.minsize(900,560)
        self.project=None; self.pdf=None; self.leaf=None; self.current=None; self.busy=False; self.stop_event=threading.Event(); self.events=queue.Queue(); self.rows={}; self.review_keys=set(); self.dirty=False; self.preview_img=None; self.preview_job=None; self.closing=False; self.selected_options=None; self.restore_leaf=None; self.restore_view=None; self.checking_update=False
        self.lang=tk.StringVar(value=LANG_NAMES.get(self.cfg.get("language",("eng","aze","tur","rus")[self.locale]).split("+")[0],LANG_NAMES["eng"])); self.arabic=tk.BooleanVar(value="+ara" in self.cfg.get("language",""))
        self.mode_key=self.cfg.get("mode","auto"); self.mode_key=self.mode_key if self.mode_key in ("auto","single","spread") else "auto"
        self.dpi=tk.StringVar(value=str(self.cfg.get("dpi",300)) if str(self.cfg.get("dpi",300)) in ("200","250","300","350","400") else "300"); self.enhance=tk.BooleanVar(value=self.cfg.get("enhance",True)); self.psm_key=6 if self.cfg.get("psm")==6 else 3
        self.filter=tk.StringVar(); self.filter_key="all"; self.zoom=tk.IntVar(value=100); self.status=tk.StringVar(value=self.t("ready")); self.count=tk.StringVar(value="0 / 0"); self.info=tk.StringVar(value=""); self.book_name=tk.StringVar(value="—")
        self.task=None; self.recognized_count=0; self.show_areas=tk.BooleanVar(value=self.cfg.get("show_areas",True)); self.auto_check=tk.BooleanVar(value=self.cfg.get("auto_check",True)); self.recent=[p for p in self.cfg.get("recent",[]) if isinstance(p,str)][:8] if isinstance(self.cfg.get("recent",[]),list) else []
        self.word_defaults={"font":"Times New Roman","size":12,"heading_size":20,"page_size":"A5","page_breaks":False,"page_numbers":True}
        if isinstance(self.cfg.get("word_defaults"),dict):self.word_defaults.update({k:v for k,v in self.cfg["word_defaults"].items() if k in self.word_defaults})
        self.settings_text=tk.StringVar(); self.doc_name=tk.StringVar(value=self.t("no_book"))
        self.run=None; self.run_info=tk.StringVar(value=""); self.zone_mode=tk.StringVar(); self.zone_history=[]; self.zone_begin=None; self.preview_bounds=None
        self.build(); self.after(80,self.poll); self.protocol("WM_DELETE_WINDOW",self.close)
        for event in ("<Command-o>","<Control-o>"): self.bind_all(event,lambda e:self.key(self.open_pdf))
        for event in ("<Command-s>","<Control-s>"): self.bind_all(event,lambda e:self.key(self.save_edits))
        for event in ("<Command-q>","<Control-q>"): self.bind_all(event,lambda e:self.key(self.close))
        for event in ("<Command-comma>","<Control-comma>"): self.bind_all(event,lambda e:self.key(self.settings_dialog))
        try: self.createcommand("::tk::mac::Quit",self.close)
        except tk.TclError: pass
        try:
            icon=Image.open(ROOT/"assets"/"BookOCR.png"); icon.thumbnail((128,128)); self.icon=ImageTk.PhotoImage(icon); self.iconphoto(True,self.icon)
        except Exception: pass
        if len(sys.argv)>1 and Path(sys.argv[1]).is_file(): self.after(200,lambda:self.load_pdf(sys.argv[1]))
        if self.auto_check.get():self.after(2500,lambda:self.check_updates(False))
    def t(self,k): return LABELS[k][self.locale]
    def key(self,fn):
        if self.grab_current() is None:fn()
        return "break"
    def save_config(self):
        try: atomic_json(CONFIG,dict(locale=self.locale,language=self.language(),mode=self.mode_key,dpi=int(self.dpi.get()),enhance=self.enhance.get(),psm=self.psm_key,show_areas=self.show_areas.get(),auto_check=self.auto_check.get(),recent=self.recent,word_defaults=self.word_defaults))
        except Exception: pass
    def language(self):
        base=next((k for k,v in LANG_NAMES.items() if v==self.lang.get()),"aze")
        return base+"+ara" if self.arabic.get() and base!="ara" else base
    def options(self): return dict(language=self.language(),mode=self.mode_key,dpi=int(self.dpi.get()),enhance=self.enhance.get(),psm=self.psm_key)
    def build(self):
        if self.preview_job:
            self.after_cancel(self.preview_job); self.preview_job=None
        for w in self.winfo_children(): w.destroy()
        self.action_widgets={}; self.action_menus={}; self.controls=[]
        self.doc_name.set(self.pdf.name if self.pdf else self.t("no_book"))
        self.update_settings_summary()
        style=ttk.Style(self)
        if "clam" in style.theme_names(): style.theme_use("clam")
        bg="#f4f2f3"; ink="#2e2729"; accent="#a61d39"
        style.configure(".",font=("Helvetica",11),background=bg,foreground=ink)
        style.configure("TFrame",background=bg); style.configure("Panel.TFrame",background="#ffffff")
        style.configure("TLabel",background=bg); style.configure("Title.TLabel",font=("Helvetica",13,"bold"),foreground=ink)
        style.configure("PanelTitle.TLabel",font=("Helvetica",11,"bold"),foreground=ink)
        style.configure("Meta.TLabel",foreground="#74686c",font=("Helvetica",10))
        style.configure("TButton",padding=(7,5),background="#ffffff",foreground=ink,bordercolor="#d9d1d4",borderwidth=1)
        style.map("TButton",background=[("active","#f4e2e7"),("disabled",bg)],foreground=[("disabled","#9a9194")])
        style.configure("TMenubutton",padding=(7,5),background="#fff",foreground=ink)
        style.configure("Accent.TButton",background=accent,foreground="#ffffff",font=("Helvetica",11,"bold"))
        style.map("Accent.TButton",background=[("active","#8b142d"),("disabled","#d1b3bc")],foreground=[("disabled","#ffffff")])
        style.configure("Treeview",rowheight=26,background="white",fieldbackground="white",foreground=ink)
        style.configure("Treeview.Heading",font=("Helvetica",10,"bold"))
        style.map("Treeview",background=[("selected","#f2dbe1")],foreground=[("selected","#78182e")])
        style.configure("TProgressbar",background=accent,troughcolor="#e7dfe2",thickness=8)
        style.configure("Progress.TFrame",background="#fff")
        style.configure("Progress.TLabel",background="#fff",foreground="#665a5f",font=("Helvetica",10))
        style.configure("ProgressCount.TLabel",background="#fff",foreground=accent,font=("Helvetica",11,"bold"))
        self.configure(background=bg)
        header=ttk.Frame(self,padding=(12,9,12,4)); header.pack(fill="x")
        ttk.Label(header,textvariable=self.doc_name,style="Title.TLabel",width=1,anchor="w").pack(side="left",fill="x",expand=True)
        ttk.Label(header,textvariable=self.settings_text,style="Meta.TLabel").pack(side="right",padx=(10,0))
        bar=ttk.Frame(self,padding=(12,2,12,7)); bar.pack(fill="x")
        def button(parent,key,fn,accent=False,lock=True,action=None,side="left",text=None):
            b=ttk.Button(parent,text=text or self.t(key),command=fn,style="Accent.TButton" if accent else "TButton")
            b.pack(side=side,padx=(0,5) if side=="left" else (5,0))
            if action:self.action_widgets.setdefault(action,[]).append(b)
            elif lock:self.controls.append(b)
            return b
        button(bar,"open",self.open_pdf,action="open")
        ttk.Separator(bar,orient="vertical").pack(side="left",fill="y",padx=5)
        button(bar,"start_short",lambda:self.start(False),True,action="start")
        button(bar,"page_short",lambda:self.start(True),action="pageocr")
        self.stop_btn=button(bar,"stop_short",self.stop,lock=False,action="pause")
        ttk.Separator(bar,orient="vertical").pack(side="left",fill="y",padx=5)
        export_btn=self.menu_button(bar,"export_menu",[("docx","ocr_word",self.export_dialog),("txt","ocr_text",self.export_text)],"export")
        export_btn.pack(side="left",padx=(0,5))
        button(bar,"settings",self.settings_dialog,action="settings",side="right")
        # Reserve space for progress BEFORE the expanding document pane.
        # A bottom-packed status row was clipped on small MacBook displays.
        self.progress_panel=ttk.Frame(self,padding=(10,5,10,5),style="Progress.TFrame")
        self.progress_panel.pack(fill="x",padx=12,pady=(0,6))
        self.progress_panel.columnconfigure(1,weight=1)
        ttk.Label(self.progress_panel,textvariable=self.status,width=25,style="Progress.TLabel").grid(row=0,column=0,sticky="w",padx=(0,10))
        self.progress=ttk.Progressbar(self.progress_panel,mode="determinate",maximum=1,length=200)
        self.progress.grid(row=0,column=1,sticky="ew",padx=(0,10))
        ttk.Label(self.progress_panel,textvariable=self.count,style="ProgressCount.TLabel").grid(row=0,column=2,sticky="e")
        self.progress_detail=ttk.Label(self.progress_panel,textvariable=self.run_info,style="Progress.TLabel",anchor="w")
        self.progress_detail.grid(row=1,column=0,columnspan=3,sticky="ew",pady=(4,0))
        self.progress_panel.bind("<Configure>",lambda e:self.progress_detail.configure(wraplength=max(200,e.width-20)))
        pane=ttk.Panedwindow(self,orient="horizontal"); pane.pack(fill="both",expand=True,padx=12,pady=(0,6))
        left=ttk.Frame(pane,padding=(0,4,8,0)); center=ttk.Frame(pane,padding=(4,4,4,0)); right=ttk.Frame(pane,padding=(8,4,0,0))
        pane.add(left,weight=0); pane.add(center,weight=3); pane.add(right,weight=3); self.main_pane=pane
        ttk.Label(left,text=self.t("pagecount"),style="PanelTitle.TLabel").pack(anchor="w",pady=(0,8))
        self.filter.set(self.t(self.filter_key)); fc=ttk.Combobox(left,textvariable=self.filter,state="readonly",values=[self.t(k) for k in ("all","filter","missing")],width=15); fc.pack(fill="x",pady=(0,6)); fc.bind("<<ComboboxSelected>>",self.filter_changed); self.controls.append(fc)
        treebox=ttk.Frame(left); treebox.pack(fill="both",expand=True)
        self.tree=ttk.Treeview(treebox,columns=("page","state"),show="headings",selectmode="browse",height=15)
        self.tree.heading("page",text="#"); self.tree.heading("state",text=self.t("state")); self.tree.column("page",width=49,stretch=False,anchor="center"); self.tree.column("state",width=101,stretch=True)
        sb=ttk.Scrollbar(treebox,orient="vertical",command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set); sb.pack(side="right",fill="y"); self.tree.pack(side="left",fill="both",expand=True); self.tree.bind("<<TreeviewSelect>>",self.on_select)
        self.tree.tag_configure("review",foreground="#a65b17"); self.tree.tag_configure("done",foreground="#28746a"); self.tree.tag_configure("pending",foreground="#8e8085")
        nav=ttk.Frame(left); nav.pack(fill="x",pady=5); button(nav,"prev",lambda:self.navigate(-1),action="prev",text="‹"); button(nav,"next",lambda:self.navigate(1),action="next",text="›")
        c_head=ttk.Frame(center); c_head.pack(fill="x",pady=(0,8))
        ttk.Label(c_head,text=self.t("original"),style="PanelTitle.TLabel").pack(side="left")
        ttk.Label(c_head,textvariable=self.info,foreground="#785b64").pack(side="right")
        areas=ttk.Frame(center); areas.pack(fill="x",pady=(0,5))
        self.zone_mode.set(self.t("view_zone"))
        zc=ttk.Combobox(areas,textvariable=self.zone_mode,values=[self.t(k+"_zone") for k in ("view","text","note","image","table","arabic","ignore")],state="readonly",width=11)
        zc.pack(side="left",fill="x",expand=True,padx=(0,5)); self.action_widgets.setdefault("zones",[]).append(zc)
        zc.bind("<<ComboboxSelected>>",lambda e:self.area_mode_changed())
        area_actions=self.menu_button(areas,"area_menu",[
            ("undo_zone","undo_zone",self.undo_zone),("reset_zone","reset_zone",self.reset_zones),
            ("zones","show_regions",self.toggle_regions),("zones","howto",lambda:messagebox.showinfo(self.t("zones"),self.t("area_tip"),parent=self))],"zones")
        area_actions.pack(side="right")
        preview=ttk.Frame(center); preview.pack(fill="both",expand=True)
        self.canvas=tk.Canvas(preview,background="#e6dfe2",highlightthickness=0)
        sy=ttk.Scrollbar(preview,orient="vertical",command=self.canvas.yview); sx=ttk.Scrollbar(preview,orient="horizontal",command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=sy.set,xscrollcommand=sx.set); sy.pack(side="right",fill="y"); sx.pack(side="bottom",fill="x"); self.canvas.pack(fill="both",expand=True)
        self.canvas.bind("<Configure>",lambda e:self.schedule_preview()); self.canvas.bind("<MouseWheel>",lambda e:self.canvas.yview_scroll(-1 if e.delta>0 else 1,"units")); self.canvas.bind("<Button-4>",lambda e:self.canvas.yview_scroll(-1,"units")); self.canvas.bind("<Button-5>",lambda e:self.canvas.yview_scroll(1,"units"))
        self.canvas.bind("<ButtonPress-1>",self.zone_press)
        self.canvas.bind("<B1-Motion>",self.zone_drag)
        self.canvas.bind("<ButtonRelease-1>",self.zone_release)
        self.canvas.bind("<Button-3>",self.zone_remove_at)
        self.canvas.bind("<Control-Button-1>",self.zone_remove_at)
        z=ttk.Frame(center); z.pack(fill="x",pady=5); ttk.Label(z,text=self.t("zoom")).pack(side="left"); self.zoom_label=ttk.Label(z,text=str(self.zoom.get())+"%"); self.zoom_label.pack(side="right"); ttk.Scale(z,from_=60,to=200,variable=self.zoom,command=lambda v:self.schedule_preview()).pack(side="left",fill="x",expand=True,padx=8)
        rh=ttk.Frame(right);rh.pack(fill="x",pady=(0,5))
        ttk.Label(rh,text=self.t("recognized"),style="PanelTitle.TLabel").pack(side="left")
        button(rh,"para_format",self.format_paragraph,action="paragraph",side="right")
        self.body=self.textbox(right,expand=True)
        nh=ttk.Frame(right);nh.pack(fill="x",pady=(8,3))
        ttk.Label(nh,text=self.t("notes_short"),style="PanelTitle.TLabel").pack(side="left")
        button(nh,"link_short",self.link_note,action="link",side="right")
        self.notes=self.textbox(right,height=4)
        self.notes_hint=ttk.Label(right,text=self.t("hint"),style="Meta.TLabel",wraplength=320)
        self.notes_hint.pack(anchor="w",fill="x",pady=(4,5))
        self.notes_hint.bind("<Configure>",lambda e:self.notes_hint.configure(wraplength=max(140,e.width)))
        actions=ttk.Frame(right); actions.pack(fill="x")
        button(actions,"save_short",self.save_edits,True,action="save")
        more=self.menu_button(actions,"more",[("recovery","recovery",self.recovery_dialog),("warnings","details",self.show_warnings)],"review_actions")
        more.pack(side="left")
        self.review_label=ttk.Label(right,text="",style="Meta.TLabel")
        self.review_label.pack(anchor="w",fill="x",pady=(4,0))
        self.review_label.bind("<Button-1>",lambda e:self.show_warnings())
        self.menu(); self.set_busy(self.busy); self.after(120,lambda:self.set_sashes(pane))
        self.set_editor(self.current); self.rebuild_list()
    def set_sashes(self,pane):
        try:
            w=pane.winfo_width(); pane.sashpos(0,170); pane.sashpos(1,max(420,170+int((w-170)*.47)))
        except tk.TclError: pass
    def textbox(self,parent,expand=False,height=12):
        f=ttk.Frame(parent); f.pack(fill="both" if expand else "x",expand=expand)
        t=tk.Text(f,wrap="word",undo=True,font=("Helvetica",14),background="#ffffff",foreground="#34292d",insertbackground="#8f1733",selectbackground="#f3cbd6",relief="flat",highlightthickness=1,highlightbackground="#e2d4d9",padx=12,pady=10,height=height)
        s=ttk.Scrollbar(f,orient="vertical",command=t.yview); t.configure(yscrollcommand=s.set); s.pack(side="right",fill="y"); t.pack(side="left",fill="both",expand=True)
        t.bind("<<Modified>>",self.modified)
        # Tk on Aqua normally maps Command clipboard operations. Explicit fallbacks.
        for seq,name in (("<Command-c>","<<Copy>>"),("<Command-v>","<<Paste>>"),("<Command-x>","<<Cut>>"),("<Command-z>","<<Undo>>"),("<Command-Shift-z>","<<Redo>>")):
            t.bind(seq,lambda e,n=name:(e.widget.event_generate(n),"break")[1])
        t.bind("<Command-a>",lambda e:(e.widget.tag_add("sel","1.0","end-1c"),"break")[1])
        return t
    def menu_button(self,parent,key,items,action):
        b=ttk.Menubutton(parent,text=self.t(key),direction="below")
        m=tk.Menu(b,tearoff=False); b.configure(menu=m)
        for a,label,fn in items:self.add_action(m,a,label,fn)
        self.action_widgets.setdefault(action,[]).append(b)
        return b

    def add_action(self,menu,action,key,fn,accelerator=None):
        args={"label":self.t(key),"command":fn}
        if accelerator:args["accelerator"]=accelerator
        menu.add_command(**args)
        self.action_menus.setdefault(action,[]).append((menu,menu.index("end")))

    def menu(self):
        menu=tk.Menu(self)
        command="⌘" if sys.platform=="darwin" else "Ctrl+"
        def section(key):
            m=tk.Menu(menu,tearoff=False);menu.add_cascade(label=self.t(key),menu=m);return m
        f=section("file")
        self.add_action(f,"open","open",self.open_pdf,command+"O")
        self.recent_menu=tk.Menu(f,tearoff=False);f.add_cascade(label=self.t("recent"),menu=self.recent_menu);self.recent_index=f.index("end");self.file_menu=f
        self.refresh_recent()
        self.add_action(f,"close_book","close_book",self.close_book)
        f.add_separator();self.add_action(f,"save","save",self.save_edits,command+"S")
        exp=tk.Menu(f,tearoff=False);f.add_cascade(label=self.t("export_menu"),menu=exp)
        self.add_action(exp,"docx","ocr_word",self.export_dialog);self.add_action(exp,"txt","ocr_text",self.export_text)
        f.add_separator();self.add_action(f,"settings","settings",self.settings_dialog,command+",")
        f.add_separator();self.add_action(f,"quit","quit",self.close,command+"Q")
        ed=section("edit")
        for a,event,shortcut in (("undo","<<Undo>>","Z"),("redo","<<Redo>>","Shift+Z"),("cut","<<Cut>>","X"),("copy","<<Copy>>","C"),("paste","<<Paste>>","V"),("select_all","<<SelectAll>>","A")):
            self.add_action(ed,"edit_text" if a!="copy" else "copy_text",a,lambda v=event:self.editor_command(v),command+shortcut)
        ed.add_separator();self.add_action(ed,"paragraph","para_format",self.format_paragraph)
        o=section("ocr")
        self.add_action(o,"start","start",lambda:self.start(False));self.add_action(o,"pageocr","pageocr",lambda:self.start(True));self.add_action(o,"pause","pause",self.stop)
        
        v=section("view")
        self.add_action(v,"prev","prev",lambda:self.navigate(-1));self.add_action(v,"next","next",lambda:self.navigate(1))
        v.add_separator();self.add_action(v,"zones","show_regions",self.toggle_regions)
        for key,step in (("zoom_in",20),("zoom_out",-20),("fit",0)):
            self.add_action(v,"zones",key,lambda n=step:self.change_zoom(n))
        r=section("review_menu")
        self.add_action(r,"link","link",self.link_note);self.add_action(r,"recovery","recovery",self.recovery_dialog);self.add_action(r,"warnings","details",self.show_warnings)
        r.add_separator();self.add_action(r,"zones","undo_zone",self.undo_zone);self.add_action(r,"zones","reset_zone",self.reset_zones)
        h=section("help")
        self.add_action(h,"setup","setup",self.setup_help)
        self.add_action(h,"help","howto",lambda:messagebox.showinfo(self.t("help"),self.t("manual")+"\n\n"+self.t("area_tip"),parent=self))
        self.add_action(h,"diagnostic","diagnostic",self.diagnostic_dialog)
        h.add_separator();self.add_action(h,"updates","updates",lambda:self.check_updates(True))
        self.add_action(h,"help","github",lambda:webbrowser.open("https://github.com/thematsur/book-ocr-studio"))
        self.add_action(h,"help","about",self.about_dialog)
        self.configure(menu=menu)

    def about_dialog(self):
        messagebox.showinfo(self.t("about"),"Book OCR Studio "+VERSION+"\nmacOS · Tesseract · PyMuPDF\n\n"+self.t("setup_msg"),parent=self)

    def editor_command(self,event):
        target=self.focus_get()
        if target not in (self.body,self.notes):return
        if self.busy and event!="<<Copy>>":return
        if event=="<<SelectAll>>":target.tag_add("sel","1.0","end-1c")
        else:target.event_generate(event)

    def refresh_recent(self):
        self.recent_menu.delete(0,"end")
        if not self.recent:self.recent_menu.add_command(label=self.t("no_recent"),state="disabled")
        else:
            for p in self.recent:
                self.recent_menu.add_command(label=Path(p).name,command=lambda path=p:self.open_recent(path))

    def open_recent(self,path):
        if self.busy or not self.save_edits():return
        if not Path(path).is_file():
            messagebox.showinfo(self.t("recent"),self.t("recent_missing"),parent=self)
            self.recent=[p for p in self.recent if p!=path];self.refresh_recent();self.save_config();return
        self.load_pdf(path)

    def close_book(self):
        if self.busy or not self.save_edits():return
        if self.preview_job:self.after_cancel(self.preview_job);self.preview_job=None
        self.project=self.pdf=self.leaf=self.current=None; self.selected_options=None
        self.restore_leaf=self.restore_view=None;self.preview_img=None;self.preview_bounds=None;self.zone_history=[]
        self.book_name.set("—");self.doc_name.set(self.t("no_book"));self.info.set("");self.recognized_count=0;self.title("Book OCR Studio "+VERSION)
        self.run=None;self.run_info.set("");self.count.set("0 / 0");self.progress.configure(maximum=1,value=0)
        self.filter_key="all";self.filter.set(self.t("all"));self.rebuild_list();self.set_editor(None)
        self.status.set(self.t("ready"));self.show_preview();self.refresh_actions()

    def update_settings_summary(self):
        self.settings_text.set(f"{self.t('settings_summary')} {self.lang.get()} · {self.t(self.mode_key)} · {self.dpi.get()} dpi")

    def settings_dialog(self):
        if self.busy or not self.save_edits():return
        d=tk.Toplevel(self);d.title(self.t("settings"));d.transient(self);d.grab_set();d.resizable(False,False)
        f=ttk.Frame(d,padding=18);f.pack(fill="both",expand=True)
        lang=tk.StringVar(value=self.lang.get());mode=tk.StringVar(value=self.t(self.mode_key));dpi=tk.StringVar(value=self.dpi.get())
        psm=tk.StringVar(value=self.t("autocol" if self.psm_key==3 else "onecol"));enhance=tk.BooleanVar(value=self.enhance.get());arabic=tk.BooleanVar(value=self.arabic.get())
        ui=tk.StringVar(value=UI_NAMES[self.locale]);auto=tk.BooleanVar(value=self.auto_check.get());areas=tk.BooleanVar(value=self.show_areas.get())
        ttk.Label(f,text=self.t("ocr_settings"),style="PanelTitle.TLabel").grid(row=0,column=0,columnspan=2,sticky="w",pady=(0,8))
        for i,(key,var,values) in enumerate([("lang",lang,list(LANG_NAMES.values())),("layout",mode,[self.t(k) for k in ("auto","single","spread")]),("quality",dpi,["200","250","300","350","400"]),("columns",psm,[self.t("autocol"),self.t("onecol")])],1):
            ttk.Label(f,text=self.t(key)+(" (dpi)" if key=="quality" else "")).grid(row=i,column=0,sticky="w",padx=(0,20),pady=4)
            ttk.Combobox(f,textvariable=var,values=values,state="readonly",width=28).grid(row=i,column=1,sticky="ew",pady=4)
        ttk.Checkbutton(f,text=self.t("enhance"),variable=enhance).grid(row=5,column=0,columnspan=2,sticky="w",pady=(8,2))
        ttk.Checkbutton(f,text=self.t("arabic"),variable=arabic).grid(row=6,column=0,columnspan=2,sticky="w")
        ttk.Label(f,text=self.t("settings_tip"),style="Meta.TLabel",wraplength=440).grid(row=7,column=0,columnspan=2,sticky="w",pady=(8,10))
        ttk.Separator(f).grid(row=8,column=0,columnspan=2,sticky="ew",pady=(0,10))
        ttk.Label(f,text=self.t("interface_language")).grid(row=9,column=0,sticky="w",pady=4)
        ttk.Combobox(f,textvariable=ui,values=UI_NAMES,state="readonly",width=28).grid(row=9,column=1,sticky="ew")
        ttk.Checkbutton(f,text=self.t("show_regions"),variable=areas).grid(row=10,column=0,columnspan=2,sticky="w",pady=(8,2))
        ttk.Checkbutton(f,text=self.t("auto_updates"),variable=auto).grid(row=11,column=0,columnspan=2,sticky="w")
        def apply():
            new_mode=next(k for k in ("auto","single","spread") if self.t(k)==mode.get())
            new_psm=3 if psm.get()==self.t("autocol") else 6
            new_locale=UI_NAMES.index(ui.get());before=self.options()
            self.lang.set(lang.get());self.mode_key=new_mode;self.dpi.set(dpi.get());self.psm_key=new_psm
            self.enhance.set(enhance.get());self.arabic.set(arabic.get());self.show_areas.set(areas.get());self.auto_check.set(auto.get())
            changed=before!=self.options()
            d.destroy()
            if new_locale!=self.locale:self.set_locale(new_locale)
            self.update_settings_summary();self.save_config();self.draw_zones()
            if changed and self.pdf:self.apply_options()
            self.refresh_actions()
        actions=ttk.Frame(f);actions.grid(row=12,column=0,columnspan=2,sticky="ew",pady=(14,0))
        ttk.Button(actions,text=self.t("cancel"),command=d.destroy).pack(side="left")
        ttk.Button(actions,text=self.t("apply"),command=apply,style="Accent.TButton").pack(side="right")
        d.bind("<Escape>",lambda e:d.destroy())

    def action_states(self):
        idle=not self.busy;book=self.project is not None;leaf=book and self.leaf is not None;result=leaf and self.current is not None
        cancellable=self.busy and self.task in ("ocr","diagnostic","update") and not self.stop_event.is_set()
        any_result=book and self.recognized_count>0
        keys=list(self.rows)
        idx=keys.index(self.leaf.key) if leaf and self.leaf.key in self.rows else -1
        return {"open":idle,"close_book":idle and book,"save":idle and result and self.dirty,
                "settings":idle,"start":idle and book and self.recognized_count<len(self.project.leaves),"pageocr":idle and leaf,"pause":cancellable,
                "export":idle and any_result,"docx":idle and any_result,"txt":idle and any_result,
                "prev":idle and idx>0,"next":idle and 0<=idx<len(keys)-1,"zones":idle and leaf,
                "paragraph":idle and result,"link":idle and result,"warnings":idle and result,
                "recovery":idle and any_result,"review_actions":idle and any_result,"diagnostic":idle and any_result,
                "edit_text":idle and result,"copy_text":result,"updates":idle and not self.checking_update,
                "setup":idle,"help":True,"quit":True}

    def refresh_actions(self):
        if not hasattr(self,"action_widgets"):return
        states=self.action_states()
        for key,widgets in self.action_widgets.items():
            for widget in widgets:
                widget.state(["!disabled"] if states.get(key,True) else ["disabled"])
        for key,items in self.action_menus.items():
            for menu,i in items:menu.entryconfigure(i,state="normal" if states.get(key,True) else "disabled")
        if hasattr(self,"file_menu"):self.file_menu.entryconfigure(self.recent_index,state="normal" if not self.busy else "disabled")

    def toggle_regions(self):
        if self.busy:return
        self.show_areas.set(not self.show_areas.get())
        if not self.show_areas.get():self.zone_mode.set(self.t("view_zone"))
        self.draw_zones();self.save_config()

    def area_mode_changed(self):
        if self.zone_mode.get()!=self.t("view_zone") and not self.show_areas.get():
            self.show_areas.set(True);self.draw_zones()

    def change_zoom(self,delta):
        if not self.leaf:return
        self.zoom.set(max(60,min(200,self.zoom.get()+delta)) if delta else 100);self.schedule_preview()
    def setup_help(self):
        try: installed=", ".join(sorted(installed_languages())) or "—"
        except Exception as e: installed=str(e)
        messagebox.showinfo(self.t("setup"),self.t("setup_msg")+"\n\nTesseract: "+installed,parent=self)
    def set_locale(self,i):
        if self.busy or not self.save_edits(): return
        self.locale=i; self.save_config(); self.build(); self.status.set(self.t("ready") if not self.pdf else self.t("done"))
    def set_busy(self,b,task=None):
        self.busy=b
        if not b:self.task=None
        elif task:self.task=task
        for c in self.controls:
            try:c.state(["disabled"] if b else ["!disabled"])
            except tk.TclError:pass
        for t in (self.body,self.notes): t.configure(state="disabled" if b or self.current is None else "normal")
        self.refresh_actions()
    def modified(self,e):
        if e.widget.edit_modified():
            if self.current is not None and not self.busy: self.dirty=True; self.refresh_actions(); self.review_label.configure(text=self.t("unsaved"))
            e.widget.edit_modified(False)
    def set_editor(self,r):
        self.current=r; self.dirty=False
        for t,val in ((self.body,r.get("body","") if r else ""),(self.notes,"\n".join(n["number"]+" | "+n["text"].replace("\n"," ") for n in r.get("notes",[])) if r else "")):
            t.configure(state="normal"); t.delete("1.0","end"); t.insert("1.0",val); t.edit_reset(); t.edit_modified(False); t.configure(state="disabled" if r is None or self.busy else "normal")
        self.body.tag_configure("reference",foreground="#087d83",background="#e0f2ef")
        self.body.tag_configure("lowconf",background="#fff2c9")
        if r:
            for m in re.finditer(r"\[fn:\d{1,3}\]",r["body"]): self.body.tag_add("reference",f"1.0+{m.start()}c",f"1.0+{m.end()}c")
            uncertain={x["text"] for x in r.get("uncertain",[]) if len(x["text"])>1}
            for m in re.finditer(r"\S+",r["body"]):
                if m.group() in uncertain: self.body.tag_add("lowconf",f"1.0+{m.start()}c",f"1.0+{m.end()}c")
        self.review_label.configure(text=(f"{r.get('confidence',0):.0f}% · {self.t('review')}" if needs_review(r) else f"{r.get('confidence',0):.0f}%") if r else "")
        self.apply_editor_styles()
        self.dirty=False; self.refresh_actions()
    def apply_editor_styles(self):
        if not self.current:return
        for tag in self.body.tag_names():
            if tag.startswith("format_"):self.body.tag_delete(tag)
        offset=0
        for i,(block,fmt) in enumerate(paragraph_records(self.current)):
            text=self.current.get("body","");start=text.find(block,offset)
            if start<0:continue
            offset=start+len(block); tag="format_"+str(i)
            style=fmt.get("style"); size=17 if style=="heading" else 15 if style=="subheading" else 14
            flags=("bold " if fmt.get("bold") or style in ("heading","subheading") else "")+("italic " if fmt.get("italic") else "")+("underline" if fmt.get("underline") else "")
            align=fmt.get("align","left");align="left" if align=="justify" else align
            self.body.tag_configure(tag,font=("Helvetica",size,flags.strip() or "normal"),justify=align,lmargin1=14 if fmt.get("indent") else 0)
            self.body.tag_add(tag,f"1.0+{start}c",f"1.0+{offset}c")
            for j,r in enumerate(fmt.get("runs",[])):
                a,e=r.get("start",0),r.get("end",0)
                if not (0<=a<e<=len(block)):continue
                f=dict(fmt);f.update(r)
                runflags=("bold " if f.get("bold") or style in ("heading","subheading") else "")+("italic " if f.get("italic") else "")+("underline" if f.get("underline") else "")
                run_tag=f"format_{i}_run_{j}"
                self.body.tag_configure(run_tag,font=("Helvetica",size,runflags.strip() or "normal"))
                self.body.tag_add(run_tag,f"1.0+{start+a}c",f"1.0+{start+e}c")

    def format_paragraph(self):
        if self.busy or not self.current:return
        cursor=len(self.body.get("1.0","insert"))
        if not self.save_edits():return
        body=self.current.get("body",""); records=paragraph_records(self.current)
        if not records:return
        offset=0;index=0
        for i,(text,_) in enumerate(records):
            at=body.find(text,offset)
            if at<0:continue
            index=i;offset=at+len(text)
            if cursor<=offset:break
        current=dict(records[index][1]);d=tk.Toplevel(self);d.title(self.t("para_format"));d.transient(self);d.grab_set()
        f=ttk.Frame(d,padding=14);f.pack(fill="both")
        ttk.Label(f,text=self.t("format_hint"),wraplength=350).pack(anchor="w",pady=(0,8))
        styles=("normal","heading","subheading","verse","quote","list")
        aligns=("left","center","right","justify")
        sv=tk.StringVar(value=self.t((current.get("style") if current.get("style") in styles else "normal")+"_style"))
        av=tk.StringVar(value=self.t((current.get("align") if current.get("align") in aligns else "left")+"_align"))
        ttk.Combobox(f,textvariable=sv,values=[self.t(x+"_style") for x in styles],state="readonly",width=25).pack(fill="x",pady=3)
        ttk.Combobox(f,textvariable=av,values=[self.t(x+"_align") for x in aligns],state="readonly",width=25).pack(fill="x",pady=3)
        opts={k:tk.BooleanVar(value=current.get(k,False)) for k in ("bold","italic","underline","rtl","indent")}
        for k,v in opts.items():ttk.Checkbutton(f,text=self.t(k),variable=v).pack(anchor="w")
        def go():
            fmt=[dict(old,text=t) for t,old in records]
            fmt[index].update(style=next(x for x in styles if self.t(x+"_style")==sv.get()),align=next(x for x in aligns if self.t(x+"_align")==av.get()),**{k:v.get() for k,v in opts.items()})
            r=dict(self.current);r["styles"]=fmt;r["edited"]=True
            try:self.project.put(self.leaf,r)
            except Exception as err:self.error(err);return
            self.current=r;self.apply_editor_styles();d.destroy()
        ttk.Button(f,text=self.t("save"),command=go,style="Accent.TButton").pack(pady=8)
    def show_warnings(self):
        if self.busy or not self.current:return
        r=self.current
        messagebox.showinfo(self.t("review"),"\n".join(r.get("warnings",[]))+"\n\n"+"\n".join(x["reason"]+": "+x["text"] for x in r.get("ignored_text",[]) if x["text"])+"\n"+"\n".join(x.get("kind","")+": "+x.get("text","")[:500] for x in r.get("recovery",[])[:10])+"\n\n"+", ".join(f'{x["text"]} ({x["conf"]:.0f}%)' for x in r.get("uncertain",[])[:25]),parent=self)
    def link_note(self):
        if self.busy or not self.current:return
        numbers=[]
        for line in self.notes.get("1.0","end-1c").splitlines():
            m=re.match(r"\s*(\d{1,3})\s*\|",line)
            if m:numbers.append(str(int(m.group(1))))
        if not numbers:messagebox.showinfo(self.t("link"),self.t("duplicate"),parent=self);return
        pos=self.body.index("insert")
        d=tk.Toplevel(self);d.title(self.t("link"));d.transient(self);d.grab_set()
        f=ttk.Frame(d,padding=14);f.pack(fill="both")
        ttk.Label(f,text=self.t("link_hint"),wraplength=370).pack(pady=8)
        var=tk.StringVar(value=numbers[0]);c=ttk.Combobox(f,textvariable=var,values=numbers,state="readonly");c.pack(pady=8)
        def go():
            n=var.get()
            if f"[fn:{n}]" in self.body.get("1.0","end-1c"):
                messagebox.showwarning(self.t("error"),"["+n+"] — reference already exists",parent=d);return
            d.destroy();self.body.insert(pos,f"[fn:{n}]");self.body.focus_set();self.dirty=True;self.refresh_actions()
        ttk.Button(f,text=self.t("link"),command=go,style="Accent.TButton").pack(pady=8)
    def save_edits(self):
        if not self.current or not self.leaf or not self.dirty:return True
        if self.busy:return False
        notes=[]; seen=set()
        for line in self.notes.get("1.0","end-1c").splitlines():
            if not line.strip(): continue
            m=re.fullmatch(r"\s*(\d{1,3})\s*\|\s*(.+)",line)
            if not m or (n:=str(int(m.group(1)))) in seen:
                messagebox.showwarning(self.t("error"),self.t("duplicate"),parent=self); return False
            seen.add(n); original=next((x for x in self.current.get("notes",[]) if str(x["number"])==n),{})
            notes.append(dict(original,number=n,text=m.group(2)))
        r=dict(self.current); r["body"]=self.body.get("1.0","end-1c"); r["notes"]=notes; r["edited"]=True; r["styles"]=[dict(fmt,text=t) for t,fmt in paragraph_records(r)]
        ids=set(re.findall(r"\[fn:(\d{1,3})\]",r["body"]))
        r["warnings"]=[w for w in r.get("warnings",[]) if not w.startswith(("unlinked_note:","duplicate_note:","unresolved_reference:"))]
        r["warnings"] += ["unlinked_note:"+n for n in sorted(seen-ids)] + ["unresolved_reference:"+n for n in sorted(ids-seen)]
        try: self.project.put(self.leaf,r)
        except Exception as e: self.error(e); return False
        self.current=r; self.dirty=False; self.update_row(self.leaf); self.refresh_progress(); self.review_label.configure(text=f"{r.get('confidence',0):.0f}% · {self.t('review')}" if needs_review(r) else f"{r.get('confidence',0):.0f}%"); self.status.set(self.t("saved")); self.refresh_actions(); return True
    def open_pdf(self):
        if self.busy or not self.save_edits():return
        p=filedialog.askopenfilename(parent=self,filetypes=[("PDF","*.pdf")])
        if p:self.load_pdf(p)
    def load_pdf(self,p):
        if self.busy:return
        self.restore_leaf=None; self.restore_view=None; self.pdf=Path(p).resolve(); self.book_name.set(self.pdf.name); self.doc_name.set(self.pdf.name); self.load_project()
    def load_project(self):
        if not self.pdf:return
        try: opts=self.options()
        except Exception as e:self.error(e);return
        self.stop_event.clear(); self.set_busy(True,"load"); self.status.set(self.t("loading")); pdf=self.pdf
        def worker():
            try: self.events.put(("project",Project(pdf,**opts)))
            except Exception as e: self.events.put(("project_error",str(e)))
        threading.Thread(target=worker,daemon=True).start()
    def apply_options(self):
        if self.busy or not self.save_edits():return
        self.restore_leaf=self.leaf; self.restore_view=(self.canvas.xview()[0],self.canvas.yview()[0]); self.save_config(); self.load_project()
    def filter_changed(self,e=None):
        if not self.save_edits(): self.filter.set(self.t(self.filter_key));return
        self.filter_key=next((k for k in ("all","filter","missing") if self.t(k)==self.filter.get()),"all"); self.rebuild_list()
    def rebuild_list(self):
        self.tree.delete(*self.tree.get_children()); self.rows={}; self.review_keys=set()
        if not self.project:self.refresh_actions();return
        for l in self.project.leaves:
            try:r=self.project.get(l)
            except Exception:r=None
            key="pending" if not r else ("review" if needs_review(r) else "done")
            if key=="review":self.review_keys.add(l.key)
            if self.filter_key=="missing" and r or self.filter_key=="filter" and key!="review":continue
            label=str(l.page+1)+("" if l.side=="S" else " "+l.side)
            self.tree.insert("","end",iid=l.key,values=(label,self.t(key)),tags=(key,)); self.rows[l.key]=l
        self.refresh_progress()
        key=self.leaf.key if self.leaf and self.leaf.key in self.rows else next(iter(self.rows),None)
        if key:
            self.tree.selection_set(key); self.tree.see(key); self.select_leaf(self.rows[key])
        else:self.leaf=None; self.info.set(""); self.set_editor(None); self.preview_bounds=None; self.show_preview()
    def update_row(self,l):
        r=self.project.get(l); k="pending" if not r else "review" if needs_review(r) else "done"
        if k=="review":self.review_keys.add(l.key)
        else:self.review_keys.discard(l.key)
        if self.tree.exists(l.key):
            self.tree.set(l.key,"state",self.t(k)); self.tree.item(l.key,tags=(k,))
    def on_select(self,e=None):
        if self.busy:return
        sel=self.tree.selection()
        if not sel or sel[0] not in self.rows:return
        if self.leaf and self.leaf.key==sel[0]:return
        if not self.save_edits():
            if self.leaf and self.tree.exists(self.leaf.key):self.tree.selection_set(self.leaf.key)
            return
        self.select_leaf(self.rows[sel[0]])
    def select_leaf(self,l):
        self.zone_history=[]; self.zone_begin=None; self.preview_bounds=None
        self.leaf=l; self.info.set(l.key.replace("p","").replace("_S","").lstrip("0")); self.set_editor(self.project.get(l)); self.schedule_preview()
    def navigate(self,d):
        if self.busy:return
        keys=list(self.rows)
        if not keys:return
        i=keys.index(self.leaf.key) if self.leaf and self.leaf.key in keys else 0
        key=keys[max(0,min(len(keys)-1,i+d))]; self.tree.selection_set(key); self.tree.see(key); self.on_select()
    def schedule_preview(self):
        if self.preview_job:
            try:self.after_cancel(self.preview_job)
            except tk.TclError: pass
        self.preview_job=self.after(140,self.show_preview)
    def show_preview(self):
        self.preview_job=None; self.zoom_label.configure(text=f"{self.zoom.get()}%")
        if not self.project or not self.leaf:
            self.canvas.delete("all"); self.canvas.configure(scrollregion=(0,0,0,0))
            msg=self.t("welcome") if not self.project else self.t("noocr")
            self.canvas.create_text(max(100,self.canvas.winfo_width()/2),max(60,self.canvas.winfo_height()/2),text=msg,fill="#74686c",font=("Helvetica",13),width=max(160,self.canvas.winfo_width()-30),justify="center")
            return
        try:
            im=render(self.project.pdf,self.leaf,dpi=105,max_side=1900,gray=False)
            w=max(160,self.canvas.winfo_width()-20)*self.zoom.get()/100
            h=int(im.height*w/im.width); im=im.resize((max(1,int(w)),max(1,h)),Image.Resampling.LANCZOS)
            self.preview_img=ImageTk.PhotoImage(im); self.canvas.delete("all"); cw=max(int(w)+20,self.canvas.winfo_width()); self.canvas.create_image(cw/2,10,image=self.preview_img,anchor="n"); self.canvas.configure(scrollregion=(0,0,cw,h+20)); self.preview_bounds=((cw-int(w))/2,10,int(w),max(1,h)); self.draw_zones()
            if self.restore_view is not None:
                self.canvas.xview_moveto(self.restore_view[0]); self.canvas.yview_moveto(self.restore_view[1]); self.restore_view=None
        except Exception as e:self.status.set(str(e))
    def active_zones(self):
        if not self.project or not self.leaf:return []
        stored=self.project.get_zones(self.leaf)
        return stored if stored is not None else (self.current or {}).get("zones",[])
    def draw_zones(self):
        self.canvas.delete("region")
        if not self.show_areas.get() or not self.preview_bounds or not self.leaf or not self.project:return
        x,y,w,h=self.preview_bounds
        colors={"text":"#258440","note":"#336dd0","image":"#d78119","table":"#8435b5","arabic":"#0098a8","ignore":"#b71f3d"}
        shown=self.active_zones()
        if self.project.get_zones(self.leaf) is None:shown=(self.current or {}).get("text_preview",[])+shown
        for z in shown:
            a,b,d,e=z["rect"]; color=colors[z["kind"]]
            self.canvas.create_rectangle(x+a*w,y+b*h,x+d*w,y+e*h,outline=color,width=2,dash=(5,3) if z.get("reason")!="manual" else (),tags="region")
            self.canvas.create_text(x+a*w+3,y+b*h+3,text=self.t(z["kind"]+"_zone"),fill=color,anchor="nw",font=("Helvetica",10,"bold"),tags="region")
    def zone_pos(self,event):
        if not self.preview_bounds:return None
        x,y,w,h=self.preview_bounds
        return max(0,min(1,(self.canvas.canvasx(event.x)-x)/w)),max(0,min(1,(self.canvas.canvasy(event.y)-y)/h))
    def zone_press(self,event):
        if self.busy or not self.leaf or not self.show_areas.get() or self.zone_mode.get()==self.t("view_zone"):return
        self.zone_begin=self.zone_pos(event)
    def zone_drag(self,event):
        if self.zone_begin is None or not self.preview_bounds:return
        p=self.zone_pos(event)
        if p is None:return
        x,y,w,h=self.preview_bounds;a,b=self.zone_begin;d,e=p
        self.canvas.delete("draft");self.canvas.create_rectangle(x+a*w,y+b*h,x+d*w,y+e*h,outline="#a61538",width=2,dash=(4,2),tags="draft")
    def zone_release(self,event):
        if self.zone_begin is None:return
        a,b=self.zone_begin;self.zone_begin=None;self.canvas.delete("draft")
        p=self.zone_pos(event)
        if not p or self.busy:return
        d,e=p
        if abs(a-d)<.012 or abs(b-e)<.012:return
        kind=next((k for k in ("text","note","image","table","arabic","ignore") if self.zone_mode.get()==self.t(k+"_zone")),None)
        if not kind:return
        old=self.project.get_zones(self.leaf)
        # First edit starts with auto areas except automatic frame masks (recomputed).
        zs=list(self.active_zones())
        self.zone_history.append(old)
        zs.append(zone(kind,[a,b,d,e]));self.project.put_zones(self.leaf,zs);self.draw_zones();self.status.set(self.t("area_saved"))
    def zone_remove_at(self,event):
        if self.busy or not self.leaf or not self.show_areas.get():return "break"
        p=self.zone_pos(event)
        if p is None:return "break"
        x,y=p; zs=list(self.active_zones())
        matches=[(i,(z["rect"][2]-z["rect"][0])*(z["rect"][3]-z["rect"][1])) for i,z in enumerate(zs) if z["rect"][0]<=x<=z["rect"][2] and z["rect"][1]<=y<=z["rect"][3]]
        if matches:
            self.zone_history.append(self.project.get_zones(self.leaf));zs.pop(min(matches,key=lambda q:q[1])[0])
            self.project.put_zones(self.leaf,zs);self.draw_zones();self.status.set(self.t("area_saved"))
        return "break"
    def undo_zone(self):
        if self.busy or not self.leaf:return
        old=self.project.get_zones(self.leaf)
        if self.zone_history: value=self.zone_history.pop()
        elif old: value=old[:-1]
        else:return
        self.project.put_zones(self.leaf,value);self.draw_zones();self.status.set(self.t("area_saved"))
    def reset_zones(self):
        if self.busy or not self.leaf:return
        self.zone_history.append(self.project.get_zones(self.leaf));self.project.put_zones(self.leaf,None);self.draw_zones();self.status.set(self.t("area_saved"))
    def start(self,one):
        if self.busy or not self.save_edits():return
        if not self.project:messagebox.showinfo(self.t("error"),self.t("no_file"),parent=self); return
        if self.options()!=self.selected_options: messagebox.showinfo(self.t("options"),self.t("settings_changed"),parent=self); return
        try:
            available=installed_languages();required=set(self.language().split("+"))
            if "ara" in required and "ara" not in available:raise RuntimeError(self.t("arabic_missing"))
            if not required<=available:raise RuntimeError(self.t("language_missing"))
        except Exception as e:self.error(e);return
        if one:
            if not self.leaf:return
            leaves=[self.leaf]
            if self.current and not messagebox.askyesno(self.t("pageocr"),self.t("replace"),parent=self):return
        else:leaves=[l for l in self.project.leaves if self.project.get(l) is None]
        if not leaves:self.status.set(self.t("done"));return
        self.stop_event.clear(); self.set_busy(True,"ocr"); self.status.set(self.t("working")); project=self.project
        self.run={"start":time.monotonic(),"total":len(leaves),"finished":0,"key":"","error":False,"done_seconds":0.0,"page_started":None}
        self.refresh_progress()
        self.update_run_info()
        def worker():
            try:
                for l in leaves:
                    if self.stop_event.is_set():break
                    started=time.monotonic()
                    self.events.put(("working",(l.key,started)))
                    project.process(l,self.stop_event.is_set)
                    self.events.put(("recognized",(l,time.monotonic()-started)))
                    self.events.put(("page",l))
                    for changed in getattr(project,"header_updates",[]):
                        if changed!=l:self.events.put(("page",changed))
            except Cancelled: pass
            except Exception as e:self.events.put(("error",str(e)))
            finally:self.events.put(("finish",None))
        threading.Thread(target=worker,daemon=True).start()
    def refresh_progress(self):
        if not self.project:return
        n=self.project.completed(); self.recognized_count=n; total=len(self.project.leaves); self.count.set(f"{n} / {total} · {100*n/max(total,1):.1f}%"); self.progress.configure(maximum=max(total,1),value=n)
    @staticmethod
    def duration(seconds):
        if seconds is None:return "—"
        n=max(0,round(seconds));h,rem=divmod(n,3600);m,s=divmod(rem,60)
        return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
    def update_run_info(self):
        if not self.run:return
        r=self.run;elapsed=time.monotonic()-r["start"];n=r["finished"];total=r["total"]
        eta=progress_estimate(total,n,r["done_seconds"])
        # While a leaf is in progress, subtract its elapsed time from the
        # estimate for the remaining leaves; keep the next-leaf estimate nonnegative.
        if eta is not None and r["page_started"] is not None:
            eta=max(1,eta-(time.monotonic()-r["page_started"]))
        key=r["key"].lstrip("p0").replace("_"," ") if r["key"] else "—"
        label=f"{self.t('run_page')}: {key}  ·  {n}/{total} ({100*n/max(total,1):.1f}%)  ·  {self.t('elapsed')}: {self.duration(elapsed)}  ·  {self.t('remaining')}: {self.duration(eta) if eta is not None else self.t('calculating')}  ·  {self.t('review')}: {len(self.review_keys)}"
        if label!=self.run_info.get():self.run_info.set(label)
    def stop(self):
        if self.busy and self.task in ("ocr","diagnostic","update"):
            self.stop_event.set(); self.status.set(self.t("stopping")); self.refresh_actions()
        elif self.busy:self.status.set(self.t("busy_wait"))
    def poll(self):
        # Never allow an individual redraw/status error to strand the queue.
        # A worker's finish message must still be processed.
        keep=True
        try:
            for _ in range(50):
                try:kind,value=self.events.get_nowait()
                except queue.Empty:break
                try:
                    if self.dispatch_event(kind,value):
                        keep=False;break
                except Exception:
                    traceback.print_exc()
                    if kind in ("finish","project","project_error","update_staged"):
                        self.run=None
                        self.busy=False
                        try:self.set_busy(False)
                        except Exception:traceback.print_exc()
                        if self.closing:
                            self.close();keep=False;break
            if keep and self.run and not self.closing:self.update_run_info()
        except Exception:traceback.print_exc()
        finally:
            if keep:
                try:
                    if self.winfo_exists():self.after(80,self.poll)
                except tk.TclError:pass

    def dispatch_event(self,kind,value):
        if kind=="project":
            self.project=value; self.title("Book OCR Studio "+VERSION+" — "+value.pdf.name); self.selected_options=self.options(); self.run_info.set(""); self.recent=[str(value.pdf)]+[p for p in self.recent if p!=str(value.pdf)][:7]; self.refresh_recent()
            if self.restore_leaf:
                self.leaf=closest_leaf(value.leaves,self.restore_leaf)
                self.filter_key="all"; self.filter.set(self.t("all"))
            else:self.leaf=None;self.filter_key="all";self.filter.set(self.t("all"))
            self.restore_leaf=None
            self.set_busy(False)
            if self.closing: self.close(); return True
            self.rebuild_list(); self.save_config(); self.status.set(self.t("done") if self.recognized_count==len(value.leaves) else self.t("completed")+f": {self.recognized_count}/{len(value.leaves)}")
        elif kind=="project_error":
            self.restore_leaf=None; self.restore_view=None
            self.set_busy(False)
            if self.closing: self.close(); return True
            self.pdf=self.project.pdf if self.project else None; self.book_name.set(self.pdf.name if self.pdf else "—"); self.doc_name.set(self.pdf.name if self.pdf else self.t("no_book"))
            if self.selected_options:
                o=self.selected_options; key=o["language"].split("+")[0]; self.lang.set(LANG_NAMES.get(key,LANG_NAMES["eng"])); self.arabic.set("+ara" in o["language"])
                self.mode_key=o["mode"];self.dpi.set(str(o["dpi"]));self.enhance.set(o["enhance"]);self.psm_key=o["psm"]
            self.update_settings_summary();self.save_config();self.error(value)
        elif kind=="working":
            # v0.6 sent diagnostic progress as a plain string and crashed this
            # dispatcher before the finish event could ever be received.
            if isinstance(value,str):
                self.status.set(self.t("diagnostic")+" · "+value); return
            key,started=value
            self.status.set(self.t("working")+" "+key)
            if self.run:self.run["key"]=key; self.run["page_started"]=started
        elif kind=="diagnostic_progress":
            n,total=value
            self.status.set(f"{self.t('diagnostic')} · {n}/{total}")
        elif kind=="recognized":
            leaf,seconds=value
            if self.run:
                self.run["finished"]+=1;self.run["done_seconds"]+=seconds;self.run["page_started"]=None
                self.update_run_info()
        elif kind=="page":
            if self.closing:return
            self.update_row(value); self.refresh_progress();self.refresh_actions()
            if self.leaf==value: self.set_editor(self.project.get(value)); self.draw_zones()
        elif kind=="error":
            if self.run:self.run["error"]=True
            if not self.closing:self.error(value)
        elif kind=="finish":
            final_status="done"
            if self.run:
                self.update_run_info()
                final_status="run_error" if self.run["error"] else "stopped" if self.run["finished"]<self.run["total"] else "done"
                if final_status!="done":
                    self.run_info.set(f"{self.t(final_status)} · {self.run['finished']}/{self.run['total']} · {self.t('elapsed')}: {self.duration(time.monotonic()-self.run['start'])}")
                self.run=None
            self.set_busy(False)
            if self.closing: self.close(); return True
            self.rebuild_list()
            self.status.set(self.t(final_status))
        elif kind=="diagnostic_done":
            self.status.set(self.t("done"))
            if not self.closing:messagebox.showinfo(self.t("diagnostic"),str(value),parent=self)
        elif kind=="update_checked":
            self.checking_update=False; self.refresh_actions()
            release,manual=value
            if release and not self.busy and not self.closing and self.grab_current() is None:
                if manual:self.status.set(self.t("update_available")+release["version"])
                if messagebox.askyesno(self.t("updates"),self.t("update_available")+release["version"]+"\n\n"+release["notes"][:1200]+"\n\n"+self.t("update_confirm"),parent=self):
                    self.begin_update(release)
            elif manual and not release:self.status.set(self.t("latest"));messagebox.showinfo(self.t("updates"),self.t("latest"),parent=self)
        elif kind=="update_error":
            self.checking_update=False; self.refresh_actions()
            err,manual=value
            if manual:self.error(err)
        elif kind=="update_staged":
            self.set_busy(False)
            try:
                if self.closing:
                    import shutil
                    shutil.rmtree(value[0],ignore_errors=True); self.close(); return True
                self.save_config(); updater.launch_installer(*value); self.destroy(); return True
            except Exception as e:self.error(str(e)+"\n"+self.t("update_manual"))
        elif kind=="exported":
            if not self.closing:messagebox.showinfo(self.t("exported"),str(value),parent=self)
    def error(self,e):
        self.status.set(str(e)); messagebox.showerror(self.t("error"),str(e),parent=self)
    def can_export(self):
        if self.busy or not self.save_edits():return None
        if not self.project:messagebox.showinfo(self.t("error"),self.t("no_file"),parent=self);return None
        partial=self.project.completed()!=len(self.project.leaves)
        if partial and not messagebox.askyesno(self.t("export"),self.t("partial"),parent=self):return None
        return partial
    def export_dialog(self):
        partial=self.can_export()
        if partial is None:return
        d=tk.Toplevel(self); d.title(self.t("format")); d.transient(self); d.grab_set(); d.resizable(False,False)
        f=ttk.Frame(d,padding=18); f.pack(fill="both")
        defaults=self.word_defaults; font=tk.StringVar(value=defaults["font"]); size=tk.StringVar(value=str(defaults["size"])); heading=tk.StringVar(value=str(defaults["heading_size"])); paper=tk.StringVar(value=defaults["page_size"]); breaks=tk.BooleanVar(value=defaults["page_breaks"]); numbers=tk.BooleanVar(value=defaults["page_numbers"])
        for i,(k,var,vals) in enumerate([("font",font,["Times New Roman","Arial","Georgia","Cambria"]),("body_size",size,["10","11","12","13","14","15","16"]),("heading_size",heading,["16","18","20","22","24"]),("paper",paper,["A5","A4"])]):
            ttk.Label(f,text=self.t(k)).grid(row=i,column=0,sticky="w",pady=6,padx=(0,20)); ttk.Combobox(f,textvariable=var,values=vals,state="readonly",width=23).grid(row=i,column=1,sticky="ew")
        ttk.Checkbutton(f,text=self.t("breaks"),variable=breaks).grid(row=5,column=0,columnspan=2,sticky="w",pady=10)
        ttk.Checkbutton(f,text=self.t("page_numbers"),variable=numbers).grid(row=6,column=0,columnspan=2,sticky="w")
        def go():
            opts=dict(font=font.get(),size=int(size.get()),heading_size=int(heading.get()),page_size=paper.get(),page_breaks=breaks.get(),page_numbers=numbers.get(),allow_partial=partial)
            d.destroy(); p=filedialog.asksaveasfilename(parent=self,initialdir=str(self.pdf.parent),initialfile=self.pdf.stem+".docx",defaultextension=".docx",filetypes=[("Word","*.docx")])
            if p:self.word_defaults={k:v for k,v in opts.items() if k!="allow_partial"};self.save_config();self.export_worker(p,opts)
        ttk.Button(f,text=self.t("cancel"),command=d.destroy).grid(row=7,column=0,sticky="w"); ttk.Button(f,text=self.t("export"),command=go,style="Accent.TButton").grid(row=7,column=1,sticky="e")
    def export_worker(self,p,opts):
        self.stop_event.clear(); self.set_busy(True,"export"); self.status.set(self.t("export")+"…"); project=self.project; lang=self.locale
        def worker():
            try:
                if opts.get("txt"):export_txt(project,p,opts["allow_partial"]); msg=p
                else:
                    r=export(project,p,**opts); msg=f"{p}\n\n{LABELS['linked'][lang]}: {r['linked']}\n{LABELS['unlinked'][lang]}: {len(r['unresolved'])}\n.ocr-report.json"
                self.events.put(("exported",msg))
            except Exception as e:self.events.put(("error",str(e)))
            finally:self.events.put(("finish",None))
        threading.Thread(target=worker,daemon=True).start()
    def export_text(self):
        partial=self.can_export()
        if partial is None:return
        p=filedialog.asksaveasfilename(parent=self,initialdir=str(self.pdf.parent),initialfile=self.pdf.stem+".txt",defaultextension=".txt",filetypes=[("Text","*.txt")])
        if p:self.export_worker(p,{"txt":True,"allow_partial":partial})
    def diagnostic_dialog(self):
        if self.busy or not self.save_edits():return
        if not self.project:messagebox.showinfo(self.t("diagnostic"),self.t("no_file"),parent=self);return
        recognized=[l for l in self.project.leaves if self.project.get(l) is not None]
        if not recognized:messagebox.showinfo(self.t("diagnostic"),self.t("no_file"),parent=self);return
        d=tk.Toplevel(self);d.title(self.t("diagnostic"));d.transient(self);d.grab_set()
        f=ttk.Frame(d,padding=15);f.pack(fill="both")
        ttk.Label(f,text=self.t("diagnostic_hint"),wraplength=470).pack(anchor="w",pady=8)
        count=tk.StringVar(value="30");ttk.Combobox(f,textvariable=count,values=["10","20","30","50","100",self.t("all_pages")],state="readonly").pack(fill="x")
        pri=tk.BooleanVar(value=True);ttk.Checkbutton(f,text=self.t("diagnostic_priority"),variable=pri).pack(anchor="w",pady=8)
        def go():
            leaves=list(recognized)
            if pri.get():leaves.sort(key=lambda l:(not needs_review(self.project.get(l)),self.project.get(l).get("confidence",0)))
            limit=len(leaves) if count.get()==self.t("all_pages") else int(count.get())
            leaves=leaves[:limit];leaves.sort(key=lambda l:(l.page,l.side))
            d.destroy()
            path=filedialog.asksaveasfilename(parent=self,initialdir=str(self.pdf.parent),initialfile=self.pdf.stem+"-OCR-diagnostics.zip",defaultextension=".zip",filetypes=[("ZIP","*.zip")])
            if not path:return
            self.stop_event.clear();self.set_busy(True,"diagnostic");self.status.set(self.t("diagnostic"));project=self.project
            def worker():
                try:
                    export_diagnostic(project,path,leaves,self.stop_event.is_set,lambda n,t:self.events.put(("diagnostic_progress",(n,t))))
                    self.events.put(("diagnostic_done",path))
                except Cancelled:pass
                except Exception as e:self.events.put(("error",str(e)))
                finally:self.events.put(("finish",None))
            threading.Thread(target=worker,daemon=True).start()
        ttk.Button(f,text=self.t("export"),command=go,style="Accent.TButton").pack(pady=8)
    def recovery_dialog(self):
        if self.busy or not self.project or not self.save_edits():return
        rows=[]
        for l in self.project.leaves:
            r=self.project.get(l)
            if not r:continue
            for i,item in enumerate(r.get("recovery",[])):rows.append((l,"recovery",i,item))
            refs=set(re.findall(r"\[fn:(\d{1,3})\]",r.get("body","")))
            for i,n in enumerate(r.get("notes",[])):
                if n["number"] not in refs:rows.append((l,"note",i,dict(n,kind="unlinked_note")))
        if not rows:messagebox.showinfo(self.t("recovery"),self.t("recovery_empty"),parent=self);return
        d=tk.Toplevel(self);d.title(self.t("recovery"));d.transient(self);d.geometry("950x620");d.grab_set()
        f=ttk.Frame(d,padding=10);f.pack(fill="both",expand=True)
        ttk.Label(f,text=self.t("recovery_hint"),wraplength=850).pack(anchor="w",pady=6)
        split=ttk.Panedwindow(f,orient="horizontal");split.pack(fill="both",expand=True)
        box=ttk.Frame(split);panel=ttk.Frame(split);split.add(box,weight=1);split.add(panel,weight=2)
        tree=ttk.Treeview(box,columns=("page","kind"),show="headings",selectmode="browse")
        tree.heading("page",text="#");tree.heading("kind",text=self.t("review"));tree.column("page",width=70,stretch=False);tree.column("kind",width=170)
        sc=ttk.Scrollbar(box,command=tree.yview);tree.configure(yscrollcommand=sc.set);sc.pack(side="right",fill="y");tree.pack(fill="both",expand=True)
        for i,(l,_,j,item) in enumerate(rows):tree.insert("","end",iid=str(i),values=(f"{l.page+1} {l.side}",item.get("kind","review")))
        pic=ttk.Label(panel);pic.pack(fill="x",pady=5)
        edit=tk.Text(panel,wrap="word",height=9);edit.pack(fill="both",expand=True)
        number=tk.StringVar();btns=ttk.Frame(panel);btns.pack(fill="x",pady=6)
        def selection():
            a=tree.selection();return rows[int(a[0])] if a else None
        def selected(e=None):
            selected=selection()
            if not selected:return
            l,typ,i,item=selected;edit.delete("1.0","end");edit.insert("1.0",item.get("text",""));number.set(str(item.get("number","")))
            pic.configure(image="");pic.image=None
            if item.get("rect"):
                try:
                    im=render_region(self.project.pdf,l,item["rect"],dpi=145,max_side=1300,gray=False);im.thumbnail((540,230))
                    pic.image=ImageTk.PhotoImage(im);pic.configure(image=pic.image)
                except Exception:pass
        def save(assign=False):
            selected=selection()
            if not selected:return
            l,typ,i,item=selected;r=self.project.get(l);t=edit.get("1.0","end-1c").strip()
            n=number.get().strip()
            if assign:
                if not re.fullmatch(r"\d{1,3}",n) or not t:return
                n=str(int(n))
                if any(x["number"]==n for j,x in enumerate(r.get("notes",[])) if typ!="note" or j!=i):messagebox.showwarning(self.t("error"),self.t("duplicate"),parent=d);return
                if typ=="recovery":
                    original=r["recovery"].pop(i);r.setdefault("resolved_recovery",[]).append(original);r.setdefault("notes",[]).append({"number":n,"text":t,"source_label":n})
                else:r["notes"][i].update(number=n,text=t)
            elif typ=="recovery":r["recovery"][i]["text"]=t
            else:r["notes"][i]["text"]=t
            r["edited"]=True;r["warnings"]=list(dict.fromkeys(r.get("warnings",[])+(["unlinked_note:"+n] if assign else [])))
            self.project.put(l,r);self.update_row(l)
            if self.leaf==l:self.set_editor(r)
            d.destroy()
            if assign:
                self.filter_key="all";self.filter.set(self.t("all"));self.leaf=l;self.rebuild_list()
        def jump():
            a=selection()
            if a:
                d.destroy();self.leaf=a[0];self.filter_key="all";self.filter.set(self.t("all"));self.rebuild_list()
        ttk.Button(btns,text=self.t("jump"),command=jump).pack(side="left")
        ttk.Button(btns,text=self.t("save"),command=save).pack(side="left",padx=4)
        ttk.Entry(btns,textvariable=number,width=5).pack(side="right")
        ttk.Button(btns,text=self.t("assign_note"),command=lambda:save(True)).pack(side="right",padx=5)
        tree.bind("<<TreeviewSelect>>",selected)
        idx=next((i for i,r in enumerate(rows) if r[0]==self.leaf),0);tree.selection_set(str(idx));tree.see(str(idx));selected()
    def check_updates(self,manual=True):
        if self.checking_update or (not manual and not self.auto_check.get()):return
        if self.busy:
            if not manual:self.after(20000,lambda:self.check_updates(False))
            return
        self.checking_update=True; self.refresh_actions()
        if manual:self.status.set(self.t("update_checking"))
        def worker():
            try:self.events.put(("update_checked",(updater.check(VERSION),manual)))
            except Exception as e:self.events.put(("update_error",(str(e),manual)))
        threading.Thread(target=worker,daemon=True).start()
    def begin_update(self,release):
        if self.busy or not self.save_edits():return
        self.stop_event.clear();self.set_busy(True,"update");self.status.set(self.t("update_install"))
        def worker():
            try:
                stage=updater.stage_update(release,self.stop_event.is_set)
                self.events.put(("update_staged",(stage,release["version"])))
            except Cancelled:self.events.put(("finish",None))
            except Exception as e:
                self.events.put(("error",str(e)+"\n"+self.t("update_manual")));self.events.put(("finish",None))
        threading.Thread(target=worker,daemon=True).start()
    def close(self):
        if self.busy:
            if not self.closing:
                self.closing=True;self.stop()
                self.after(10000,self.close_timeout)
            return
        self.closing=False
        if not self.save_edits():return
        self.save_config(); self.destroy()

    def close_timeout(self):
        if not self.closing:return
        if not self.busy:
            self.close();return
        prompt=("The task is still stopping. Close now? Saved OCR pages remain in the cache; unfinished work may be lost.",
                "Tapşırıq hələ dayanır. İndi bağlansın? Saxlanmış OCR səhifələri qalacaq, yarımçıq iş itə bilər.",
                "İşlem hâlâ durduruluyor. Şimdi kapatılsın mı? Kaydedilen OCR sayfaları korunur, tamamlanmamış iş kaybolabilir.",
                "Задача ещё останавливается. Закрыть сейчас? Сохранённые страницы OCR останутся в кэше; незавершённая работа может быть потеряна.")
        if messagebox.askyesno("Book OCR Studio",prompt[self.locale],parent=self):
            self.save_config();self.destroy()
        else:
            self.closing=False


if __name__=="__main__":
    # A second Dock click must not spawn another OCR worker or overwrite a cache.
    import fcntl
    lock_path=CONFIG.parent/"app.lock"
    lock_path.parent.mkdir(parents=True,exist_ok=True)
    with lock_path.open("a+") as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            root=tk.Tk(); root.withdraw()
            messagebox.showinfo("Book OCR Studio","Book OCR Studio is already running. / Программа уже открыта.",parent=root)
            root.destroy(); sys.exit(0)
        app=App()
        if len(sys.argv)==3 and sys.argv[1]=="--update-ready":
            app.after(500,lambda:updater.mark_ready(sys.argv[2]))
        app.mainloop()

