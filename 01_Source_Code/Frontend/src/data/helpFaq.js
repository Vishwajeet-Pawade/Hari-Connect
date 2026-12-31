export const HELPLINE_CONTACT = {
  phone: '1800-233-0199 (Demo Helpline)',
  shortPhone: '1800-233-0199',
  email: 'demo-dept@example.invalid',
  hours: {
    en: 'Mon – Fri, 09:45 AM – 06:15 PM',
    mr: 'सोमवार – शुक्रवार, सकाळी ०९:४५ – सायंकाळी ०६:१५',
    hi: 'सोमवार – शुक्रवार, सुबह 09:45 – शाम 06:15',
  },
  disclaimer: {
    en: 'Demo pilot prototype — not an official government service.',
    mr: 'नमुना पायलट प्रणाली — अधिकृत शासकीय सेवा नाही.',
    hi: 'डेमो पायलट प्रणाली — यह आधिकारिक सरकारी सेवा नहीं है।',
  },
};

const FAQ_BY_LANG = {
  en: [
    {
      q: '1. How do I file a civic complaint?',
      a: 'Sign in with your citizen account and choose "File a Complaint" (Standard 3-step Form) or the "Multilingual AI Voice & Chat Assistant". You can speak or type in Marathi, Hindi, or English, select the area, and optionally attach a photo or PDF (< 6 MB) and live GPS.',
    },
    {
      q: '2. How does complaint tracking work?',
      a: 'Every complaint receives a unique Tracking ID (e.g. GRV-LIVE-0001). Open "Track Complaint" or your ticket card to view the 5-stage progress tracker (Filed -> Triaged -> Assigned -> Work Done -> Confirmed), timeline updates, and answer any officer information requests.',
    },
    {
      q: '3. What does Guest mode show and protect?',
      a: 'Guest mode lets you read FAQs, browse non-sensitive community complaints, and check high-level status using a Grievance ID plus the last 4 digits of the registered phone number. Citizen names, full phone numbers, original narrative details, photos, GPS, and confidential complaints are never shown in Guest mode.',
    },
    {
      q: '4. What happens if my complaint is flagged for review?',
      a: 'Flagged or unclear complaints are never automatically rejected or deleted. They are held safely for human review, and you can clarify, edit details, or add location/photo on the exact same Ticket ID without losing your queue position. Similar complaints from multiple citizens may be grouped together for faster action while keeping each ticket private.',
    },
    {
      q: '5. How do I reach the Public Grievance Helpline?',
      a: 'For assistance with filing or tracking, call the Nanded Pilot Demo Helpline at 1800-233-0199 (Mon–Fri, 09:45 AM – 06:15 PM) or write to demo-dept@example.invalid. Use "I have this problem too" in Community Feed to highlight urgent neighborhood issues.',
    },
  ],
  mr: [
    {
      q: '१. नागरी तक्रार कशी नोंदवायची?',
      a: 'नागरिक खात्याने साइन इन करून "तक्रार नोंदवा" (सोपा फॉर्म) किंवा "AI व्हॉइस व चॅट सहाय्यक" वापरा. तुम्ही मराठी, हिंदी किंवा इंग्रजीतून बोलून किंवा लिहून तक्रार देऊ शकता, तालुका/ठिकाण निवडू शकता आणि आवश्यक असल्यास फोटो/PDF (< 6 MB) व GPS जोडू शकता.',
    },
    {
      q: '२. तक्रार ट्रॅकिंग कसे काम करते?',
      a: 'प्रत्येक तक्रारीला स्वतंत्र क्रमांक (उदा. GRV-LIVE-0001) मिळतो. "तक्रार ट्रॅक करा" मध्ये जाऊन ५-टप्प्यांची प्रगती (नोंदवले -> वर्गीकृत -> नेमलेले -> काम पूर्ण -> निश्चित पूर्ण), टप्प्यांचा इतिहास आणि अधिकाऱ्यांनी विचारलेली अतिरिक्त माहिती पाहता व पाठवता येते.',
    },
    {
      q: '३. अतिथी (Guest) मोडमध्ये काय दिसते?',
      a: 'अतिथी मोडमध्ये सार्वजनिक परिसर तक्रारी (संवेदनशील वगळून) आणि मदत व प्रश्न वाचता येतात. तसेच तक्रार क्रमांक व नोंदणीकृत मोबाइलचे शेवटचे ४ अंक टाकून फक्त मर्यादित सद्यस्थिती तपासता येते. अतिथी मोडमध्ये नाव, फोन क्रमांक, तक्रार मजकूर, फोटो किंवा GPS कधीच दाखवले जात नाहीत.',
    },
    {
      q: '४. माझी तक्रार तपासणीसाठी (Flagged) थांबवली गेली तर काय होते?',
      a: 'अस्पष्ट किंवा तपासणीसाठी थांबवलेली तक्रार कधीच आपोआप रद्द केली जात नाही. ती मानवी अधिकारी तपासणीसाठी सुरक्षित ठेवली जाते आणि तुम्ही त्याच तक्रार क्रमांकावर तपशील किंवा ठिकाण सुधारून पुन्हा पाठवू शकता.',
    },
    {
      q: '५. हेल्पलाइन आणि संपर्क माहिती काय आहे?',
      a: 'मदतीसाठी नांदेड पायलट डेमो हेल्पलाइन 1800-233-0199 (सोमवार–शुक्रवार, सकाळी ०९:४५ – सायंकाळी ०६:१५) वर संपर्क साधा किंवा demo-dept@example.invalid वर ईमेल करा.',
    },
  ],
  hi: [
    {
      q: '1. नागरिक शिकायत कैसे दर्ज करें?',
      a: 'नागरिक खाते से साइन इन करें और "शिकायत दर्ज करें" (सरल फ़ॉर्म) या "AI वॉइस व चैट सहायक" चुनें। आप मराठी, हिंदी या अंग्रेज़ी में बोलकर या लिखकर शिकायत दर्ज कर सकते हैं और चाहें तो फ़ोटो/PDF (< 6 MB) तथा GPS जोड़ सकते हैं।',
    },
    {
      q: '2. शिकायत ट्रैकिंग कैसे काम करती है?',
      a: 'हर शिकायत को एक विशिष्ट क्रमांक (जैसे GRV-LIVE-0001) मिलता है। "शिकायत ट्रैक करें" में 5-चरणीय प्रगति (दर्ज -> समीक्षित -> आवंटित -> कार्य पूर्ण -> पुष्ट पूर्ण) और अधिकारी द्वारा मांगी गई जानकारी देखी व भेजी जा सकती है।',
    },
    {
      q: '3. अतिथि (Guest) मोड में क्या दिखता है?',
      a: 'अतिथि मोड में गैर-संवेदनशील सार्वजनिक शिकायतें, FAQ और शिकायत क्रमांक + पंजीकृत मोबाइल के अंतिम 4 अंकों से केवल बुनियादी स्थिति देखी जा सकती है। नाम, फ़ोन नंबर, शिकायत विवरण, फ़ोटो या GPS कभी नहीं दिखाए जाते।',
    },
    {
      q: '4. यदि मेरी शिकायत समीक्षा के लिए रोकी (Flagged) जाए तो क्या होगा?',
      a: 'समीक्षा के लिए चिह्नित शिकायतें कभी अपने आप निरस्त नहीं होतीं। उन्हें अधिकारी समीक्षा के लिए सुरक्षित रखा जाता है और आप उसी शिकायत क्रमांक पर विवरण सुधारकर दोबारा भेज सकते हैं।',
    },
    {
      q: '5. हेल्पलाइन और संपर्क विवरण क्या हैं?',
      a: 'सहायता के लिए नांदेड़ पायलट डेमो हेल्पलाइन 1800-233-0199 (सोम–शुक्र, सुबह 09:45 – शाम 06:15) पर कॉल करें या demo-dept@example.invalid पर संपर्क करें।',
    },
  ],
};

export function getHelpFaqItems(lang = 'en') {
  if (lang === 'mr') return FAQ_BY_LANG.mr;
  if (lang === 'hi') return FAQ_BY_LANG.hi;
  return FAQ_BY_LANG.en;
}
