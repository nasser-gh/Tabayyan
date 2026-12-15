"""Lexicon of Saudi and Gulf personal names in Latin script, for LatinNameDetector.

Names are public vocabulary, not personal data: this file lists words, not
people. It was compiled by hand.

Arabic names have no single Latin spelling. "محمد" is written Mohammed,
Mohammad, Muhammad, Mohamed; "القحطاني" is Al-Qahtani, Alqahtani, Al Qahtani,
AlQahtani, Kahtani. Two things deal with that:

* ``key()`` removes the differences that carry no information: case, hyphens
  and apostrophes, doubled consonants, a final "h" after "a", q/k, ou/oo/u,
  ee/i, final y/i.
* Vowel variants that ``key()`` does not merge (Khalid / Khaled) are listed
  explicitly.

The same two rules as the Arabic lexicon apply. Words that are also ordinary
English words, titles or places are AMBIGUOUS and never count as evidence on
their own. And the benchmark's held-out names must stay OUT of this file; a
test enforces it.
"""
from __future__ import annotations

import re

_DROP = re.compile(r"[-'’`ʿʾ]")
_DOUBLE = re.compile(r"([b-df-hj-np-tv-z])\1+")


def key(token: str) -> str:
    """Normalise a Latin-script token for lexicon lookup."""
    t = _DROP.sub("", token.lower())
    t = t.replace("ph", "f").replace("q", "k").replace("dh", "d")
    t = t.replace("ou", "u").replace("oo", "u").replace("ee", "i")
    if t.endswith("y"):
        t = t[:-1] + "i"
    t = _DOUBLE.sub(r"\1", t)
    if len(t) > 3 and t.endswith("ah"):
        t = t[:-1]
    return t


def _keys(block: str) -> frozenset:
    return frozenset(key(w) for w in block.split())


# Given names that are not ordinary English words. One of these, capitalised,
# is evidence of a person on its own.
GIVEN_STRONG = _keys("""
Mohammed Mohammad Muhammad Muhammed Mohd Ahmed Ahmad Abdullah Abdallah Abdulaziz Abdelaziz
Abdulrahman Abdelrahman Abdurrahman Abdulrahim Abdulkarim Abdulmajeed Abdulmajid Abdulmajed
Abdulmohsen Abdulmohsin Abdulmuhsin Abdulelah Abdulilah Abdullatif Abdulwahab Abdulhadi
Abdulhamid Abdulhameed Abdulmalik Abdulsalam Abdulqader Abdulghani Abdulhakim Abdulrazaq
Abdulrazzak Abdulkhaliq Abdulwahid Abdulmonem Abdulnasser Abdulbari Abdulraouf Abdulfattah
Fahad Fahd Khalid Khaled Faisal Faysal Feisal Saud Saoud Turki Nasser Nasir Naser Bandar Bander
Saad Majed Majid Naif Nayef Naief Yousef Yousuf Yusuf Yousif Youssef Yusef Ibrahim Ebrahim
Omar Umar Omer Salman Sulaiman Suleiman Sulayman Soliman Salem Salim Saleh Salih Sami Samer
Samir Sameer Saeed Saeid Hamad Hamed Hamid Hameed Hamdan Hamza Hani Hatem Hatim Hisham Hesham
Husam Hossam Hussain Hussein Husain Hossein Hassan Hasan Ali Adel Adil Ayman Aiman Anas Anwar
Ammar Amer Amr Amro Bader Badr Bassam Basem Basim Bilal Belal Daifallah Emad Imad Essam Esam
Isam Fawaz Fayez Faiz Fares Faris Firas Feras Ghassan Haitham Haytham Haithem Ismail Ismaeel
Esmail Jaber Jabir Jamal Gamal Jamil Jameel Jassim Jasem Jasim Jawad Khalil Luay Loay Maher
Mahir Mahmoud Mahmood Mahmud Mansour Mansoor Mansur Marwan Mazen Mazin Meshal Mishal Mishaal
Meshari Mishari Moath Muath Moaz Muaz Mohsen Muhsin Mohannad Muhannad Munir Muneer Mounir
Musaed Musaad Mosaed Musa Mousa Moussa Mustafa Mostafa Mustapha Mutaz Moataz Mutaeb Miteb
Mutaib Meteb Nabil Nabeel Nader Nadir Nawaf Nizar Osama Usama Othman Uthman Osman Qasim Qasem
Kassem Rakan Rashed Rashid Rasheed Raed Rayan Rayyan Saif Seif Sattam Shaker Shakir Tariq
Tarek Tarik Tareq Talal Tamim Tameem Waleed Walid Wael Wail Yahya Yahia Yasser Yasir Yaser
Yazeed Yazid Zaid Zayed Zayd Zeyad Ziyad Ziad Zuhair Zuhayr Hazza Hazzaa Aziz Azeez Hadi
Jarallah Nahar Obaid Ubaid Obeid Owais Rami Ramzi Sabri Saqer Saqr Shadi Tawfiq Tawfik Tawfeeq
Wajdi Wissam Wesam Zakaria Zakariya Zaki Ayoub Ayyub Dawood Dawud Daoud Idris Edrees Younis
Younes Yunus Ishaq Yaqoub Yacoub Haroun Harun Lutfi Mamdouh Mamduh Medhat Midhat Majdi Magdy
Qusai Qusay Suhail Suhayl Sohail Taha Taher Tahir Thabit Thabet Zaher Zahir Abdu Abdo Fadi
Fahmi Fakhri Ghanim Ghanem Hazem Hazim Ihab Ehab Iyad Eyad Kamal Kamel Kamil Labib Malek Nael
Raafat Rafat Rifat Refaat Shaaban Wahid Waheed Yaseen Yasin Yassin Zayn Adnan Akram 
Ashraf Atef Atif Badran Bakr Fouad Fuad Hosni Husni Ihsan Ehsan Jalal Khalaf 
Mahdi Mehdi Mamoun Moayad Muayad Murad Nashwan Nouri Okasha Sadiq Sadeq
Safwan Salama Shafiq Shafeeq Sufyan Sofyan Tayseer Taysir Wadie Yaqub Zuhdi Mishary Meshary
Noura Nora Norah Nourah Sara Sarah Reem Haifa Hayfa Munira Muneera Monira Munirah Latifa
Lateefa Maha Amal Fatima Fatimah Fatma Aisha Aysha Ayesha Aishah Khadija Khadijah Maryam
Mariam Mariyam Zainab Zaynab Zeinab Hessa Hissa Hussa Hessah Jawaher Jawahir Mona Muna Manal
Maysa Maisa Lamia Lamya Layla Laila Leila Lina Leena Lulwa Lolwa Lulwah Abeer Abir Afnan Ahlam
Alanoud Alanood Anoud Areej Arwa Asma Asmaa Aseel Bashayer Bushra Dalal Dalia Deema Dima Dina
Ebtisam Ibtisam Eman Iman Fawzia Fawziya Ghada Ghadah Ghadeer Hanan Hanin Haneen Hanouf
Alhanouf Huda Hoda Jamila Jameela Joud Jood Kholoud Khulood Khulud Khloud Lujain Loujain Madawi
Mashael Mashail Mayada Najla Najlaa Nada Nadia Najwa Nawal Nisreen Nesreen Nouf Nuha Noha
Ohoud Ohood Rana Rania Raniya Rasha Rawan Razan Reema Rima Rehab Rihab Ruba Rola Rula Ruqayyah
Ruqaya Sahar Salma Salwa Samar Samia Samira Sameera Shahad Shahd Shatha Shaima Shaimaa Shayma
Sumaya Sumayyah Suad Souad Taghreed Tahani Wafa Wafaa Wejdan Wijdan Yara Yasmin Yasmeen Yasmine
Zahra Zahraa Ghaida Ghaidaa Jana Jouri Joury Layan Leen Lana Lara Malak Mayar Retaj Ritaj Rimas
Remas Seba Siba Tala Raghad Rahaf Renad Rinad Atheer Ashwaq Awatif Badriya Badriah Faten Fatin
Haya Hayam Hiyam Ilham Elham Intisar Jumana Jumanah Kawthar Kawther Mawaddah Nahla Naima Naeema
Rabab Safiya Safia Sawsan Thuraya Widad Zakia Mishael Moudi Moudhi Aljawhara Aljohara Jawhara
Johara Albandari Bandari Abrar Alia Aliaa Amani Amina Aminah Amira Ameera Anfal Arij Azza Basma
Bodour Budoor Dania Duaa Doaa Fadia Farah Fatin Ghazal Hadeel Hadil Hajar Hawra Ibtihal Inas
Enas Israa Esraa Jihan Jehan Lubna Maram Marwa Marwah Mirna Nabila Nadine Nagham Naglaa Nahed
Nermin Nermeen Nihal Nehal Nuran Nourhan Rajaa Randa Rawya Rawiya Reham Riham Roaa Ruaa Rowaida
Ruwaida Sabreen Safa Safaa Sanaa Shorouq Shurooq Shuruq Siham Seham Suha Soha Sulafa Tasneem
Tasnim Wala Walaa Wiam Yusra Yosra Zeina Zainah
""")

# Given names that are also ordinary English words, titles, greetings, brands
# or places. They count only next to other evidence.
GIVEN_AMBIGUOUS = _keys("""
Sultan Amir Ameer Emir Malik Salah Hind Dana Sharif Sherif Noor Nour Nur Basil Zain Zein Bayan
Mubarak Karim Kareem Jihad Riad Raja Sabah Hayat Lama Hala Amin Ameen Majd Ward Abed Islam Sana
Mai Jad Jude Ramadan Khamis Hilal Alaa Riyadh
""")

# Family names, without the "Al-" prefix. The detector accepts each one with
# or without it, joined or separate: Al-Qahtani, Alqahtani, Al Qahtani, Qahtani.
FAMILY_STRONG = _keys("""
Qahtani Kahtani Gahtani Otaibi Utaibi Otibi Oteibi Dosari Dossari Dosary Dawsari Dousari Shehri
Shahri Shihri Zahrani Harbi Mutairi Mutiri Motairi Mutayri Shammari Shamri Shamrani Shomrani
Anazi Enazi Enezi Onazi Anezi Subaie Subaei Subai Sbeai Sbaie Malki Maliki Amri Omari Juhani
Johani Jehani Asiri Aseeri Aseri Qarni Garni Karni Tamimi Tameemi Ghamdi Gamdi Ghamidi Baqami
Bugami Bogami Ahmadi Sulami Balawi Rashidi Rasheedi Rashedi Khaldi Khalidi Yami Naimi Nuaimi
Noaimi Hazmi Hazimi Amoudi Amoodi Sabban Felemban Filimban Nassif Naseef Shahrani Thaqafi
Thagafi Hothali Huthali Hudhali Luhaibi Lehaibi Juaid Thubaiti Thobaiti Sufyani Sofiani Sufiani
Ruwaili Rowaili Sharari Atawi Huwaiti Howaiti Fifi Faifi Jizani Jazani Najrani Wadei Wadai Ajmi
Ajami Marri Murri Hajri Hajeri Shamsi Kaabi Mansouri Suwaidi Sowaidi Zaabi Falasi Maktoum
Nahyan Khalifa Sudairi Tuwaijri Twaijri Tuwaijiri Ohali Angari Anqari Suwailem Swailem Sowailem
Suwaidan Humaid Humaidi Khudair Khodair Khudairi Muhanna Mohanna Omran Rumaih Romaih Rumaihi
Salloum Saloom Shaya Shaye Sheddi Shiddi Attar Bakri Banaja Bugshan Bukhari Bokhari Halawani
Jamjoom Jamjum Kabli Kaki Khayat Khayyat Khoja Khojah Linjawi Mashat Nazer Qattan Kattan Sindi
Sendi Sharbatly Turkistani Zagzoog Zaidan Zedan Zaydan Baeshen Bamusa Bajaber Bawazir Bawazeer
Bahamdan Bahashwan Badahdah Bakhsh Balubaid Binmahfouz Mahfouz Mahfooz Alamoudi Attas Aidarous
Aidaroos Saggaf Saqqaf Jifri Jefri Habshi Hebshi Khunaizi Khonaizi Awami Jishi Buali
Abualsaud Mohaimeed Muhaimeed Sulaim Rumayyan Rumaiyan Ruwais Suhaim Shuraim Shuraym Sudais
Sudays Ghunaim Ghoneim Ghonaim Jaafari Jafari Hashimi Hashemi Hakami Mubaraki Madkhali Qurashi
Kurashi Quraishi Koraishi Ansari Najjar Haddad Khatib Khateeb Khattab Sabbagh Sayegh Saigh
Sayigh Zahrawi Yamani Dagestani Daghistani Kashgari Kashghari Tashkandi Samarkandi Andijani
Marghalani Fatani Fattani Bantan Dhafiri Dhafeeri Thafiri Dhufairi Azmi Azemi Sahli Shalawi
Shalwi Oqaili Ugaili Huwaimel Fuhaid Fahaid Fuhayd Fraih Furaih Ghanam Ghannam Ghofaili
Ghufaili Kanhal Luhaidan Lehaidan Lohaidan Mogren Muqrin Mugren Nafea Nafie Nowaiser Nuwaisir
Odah Awdah Ouda Omair Umair Omairi Onaizan Oraifi Uraifi Arifi Arefi Rabiah Rabeeah Rajeh
Rumaizan Sabti Sadhan Saedan Saidan Sayari Sayyari Shalan Shaalan Shuwaier Shuaier Suwaiyel
Tayyar Tayar Thunayan Thunaian Thenayan Turaiki Wabel Wabil Zughaibi Zoghaibi
Bishi Beshi Moaiqel Muaiqil Jabri Jabry Hamdi Hamdy Hilali Helali Sayed Sayyid Khuzaim
Khozaim Jasser Jasir Jaser Qahtany Otaiby Ghamdy Harby Malky Amry Shammary Mutairy Dossary
""")

# Family names that are also English words, nationalities, titles or places.
FAMILY_AMBIGUOUS = _keys("""
Sabah Sharif Shareef Hindi Masri Shami Halabi Baghdadi Kurdi Farsi Sheikh Shaikh Saud Thani
Madani Makki Najdi Hijazi Hejazi Kuwaiti Bahraini Omani Qatari Emirati Jordani Sudani Yemeni
Qadi Kadi Kadhi Madi Zahid Zahed Tayeb Tayyib Khan Faqih Faqeeh
""")

# Family names better known as a company or brand. Alone they are not
# reported; with a given name they are.
BRAND_FAMILIES = _keys("""
Rajhi Nahdi Tamimi Habib Olayan Hokair Hukair Jomaih Jumaih Juffali Jufali Fakeeh Fakih Gosaibi
Qusaibi Kanoo Tayer Futtaim Ghurair Habtoor Dabbagh
""")

# After "Al", these are a place, a club, a bank or an organisation, never a
# family name: Al Khobar, Al Hilal, Al Jazeera, Al-Azhar.
NOT_A_FAMILY_AFTER_AL = _keys("""
Jazeera Jazira Arabiya Hilal Nassr Nasr Ittihad Ahli Shabab Ettifaq Bilad Inma Inmaa Ahlia Khobar
Kharj Ahsa Hasa Jubail Qassim Baha Jouf Jawf Madinah Medina Riyadh Qaeda Azhar Aqsa Ula Marai
Baik Haram Quds Ain Majmaah Olaya Malaz Nakheel Yasmin Narjis Rawdah Rabwa Murooj Wurud Sahafa
Aqiq Malqa Hamra Andalus Salam Faisaliah Faisaliyah Khaleej Watan Riyadiah Eqtisadiah Madina
Sharq Gharb Shamal Janoub Balad Diriyah Qatif Hofuf Mubarraz Wajh Lith Qunfudhah Bukayriyah
Zulfi Dawadmi Aflaj Uyaynah Muzahmiyah Rass Badayea Mithnab Namas Makhwah
""")

FAMILY_STRONG = (FAMILY_STRONG | BRAND_FAMILIES) - FAMILY_AMBIGUOUS
GIVEN_STRONG = GIVEN_STRONG - GIVEN_AMBIGUOUS
FAMILY_STRONG = FAMILY_STRONG - GIVEN_STRONG - GIVEN_AMBIGUOUS
FAMILY_AMBIGUOUS = FAMILY_AMBIGUOUS - GIVEN_STRONG - GIVEN_AMBIGUOUS
BRAND_FAMILIES = BRAND_FAMILIES & FAMILY_STRONG

# English words and names whose key happens to equal a lexicon entry
# ("Mary" and the family name Marri, "Rim" and Reem). Never looked up.
KEY_COLLISIONS = frozenset("ally shady sandy rim allah raid nail sale sad mary harry sunny".split())

# Words that join the parts of a name.
LINEAGE = frozenset({"bin", "bint", "ibn", "bn", "binti"})
ARTICLE = frozenset({"al", "el", "aal"})
KUNYA = frozenset({"abu", "abo", "umm", "um"})
ABD = frozenset({"abdul", "abdel", "abd", "abdal"})

# An organisation, place or royal-title word beside a name means the name
# belongs to a company, a street or a public institution, not a private person.
NOT_A_PERSON_NEAR = frozenset("""
bank hospital hospitals company co corp corporation est establishment group holding holdings
trading contracting street st road rd district dist mosque masjid university school schools
college academy institute mall tower towers center centre airport stadium park city foundation
pharmacy pharmacies clinic clinics medical restaurant hotel sons brothers bros ltd llc inc plc
market markets supermarket hypermarket plaza square avenue ave highway bridge port station
village province region governorate club fc team charity society association fund program
programme award prize chair library museum hall complex compound building bldg branch factory
farm farms dairy foods industries industrial investment investments capital finance insurance
takaful exchange motors automotive travel tourism estate properties development developments
logistics transport firm stores store bookstore jewelry jewellery perfumes sweets bakery
kitchen cafe coffee king prince princess crown custodian imam news channel tv newspaper
corps brigade army forces force organization organisation movement party front agency
ministry authority commission council committee court municipality
""".split())

# Titles, roles and ordinary words that are capitalised at the start of a
# sentence, a heading or a form field. None of them is part of a name. Matched
# on the lower-cased word itself, not on its key.
NOT_A_NAME = frozenset("""
said may been ya'll yall y'all computer none null true false nil undefined unknown anonymous
test testing example sample default admin guest root system
world everyone everybody there guys folks friend friends ladies gentlemen
mr mrs ms miss dr eng engr prof sheikh shaikh sheikha sir madam dear hi hello hey thanks thank
regards best kind sincerely customer customers client clients patient patients employee
employees caller user users team all valued colleagues member members applicant beneficiary
manager director supervisor officer agent admin administrator support service services care
safety success experience relations self portal record records id name number no information
info data file files account accounts satisfaction complaint feedback journey onboarding
handbook benefits engagement affairs rights education access flow admission discharge privacy
details status date time department dept section unit office hr it finance sales marketing
operations legal compliance security procurement
the a an this that these those it its he she they we you i my your his her our their me him us
them and or but if so as at by for from in into of on to with without about after before over
under between through during until while because since than then there here where when what
which who whom whose why how not no yes do does did done be is are was were been being have has
had will would can could should shall may might must
please kindly note also just only still already again now today tomorrow yesterday tonight
call contact email mail send sent forward reply ask tell told say said see saw meet met visit
check review confirm approve approved reject rejected update updated change add remove delete
create open close closed transfer transferred pay paid refund charge charged issue issued book
booked cancel cancelled order ordered deliver delivered pick get got give gave take took make
made need want let help find found use used follow following attached regarding per via re fw
fwd cc bcc subject ref reference ticket case request invoice receipt payment balance amount
total price cost fee salary offer letter contract agreement report form application appointment
meeting schedule new old first last next previous current other another each every any some
many more most less few several both either neither one two three four five six seven eight
nine ten monday tuesday wednesday thursday friday saturday sunday january february march april
june july august september october november december jan feb mar apr jun jul aug sep sept oct
nov dec am pm sar usd vat iban mrn dob id cr
saudi arabia arabian riyadh jeddah makkah mecca madinah medina dammam khobar dhahran taif tabuk
abha jazan najran hail buraidah yanbu jubail gulf arab arabic english islamic kingdom ksa uae
gcc national international general public private main central north south east west eastern
western northern southern
""".split())

__all__ = [
    "key", "GIVEN_STRONG", "GIVEN_AMBIGUOUS", "FAMILY_STRONG", "FAMILY_AMBIGUOUS",
    "BRAND_FAMILIES", "NOT_A_FAMILY_AFTER_AL", "KEY_COLLISIONS", "LINEAGE", "ARTICLE", "KUNYA", "ABD", "NOT_A_PERSON_NEAR", "NOT_A_NAME",
]
