/**
 * VayuShield AI — Frontend Application Controller
 * High-performance, modular Single Page Application logic.
 */

// Application State
const state = {
  city: 'Delhi',
  language: 'en',
  activeTab: 'home',
  csrfToken: null,
  airQuality: null,
  forecast: [],
  swaps: [],
  selectedSwapId: 'car_to_metro',
  communityGroups: [],
  selectedGroupId: null,
  chatHistory: []
};

// Utilities & Accessibility Announcements
function announceToScreenReader(message) {
  const el = document.getElementById('srAnnouncement');
  if (el) {
    el.innerText = '';
    setTimeout(() => {
      el.innerText = message;
    }, 50);
  }
}

async function fetchServerSessionId() {
  try {
    const res = await fetch('/api/session', { credentials: 'same-origin' });
    if (res.ok) {
      const data = await res.json();
      state.csrfToken = data.csrf_token || null;
    }
  } catch (err) {
    console.warn('Could not initialize server session:', err);
  }
}

function apiFetch(url, options = {}) {
  const opts = { ...options, credentials: 'same-origin' };
  opts.headers = { ...opts.headers };
  const method = (opts.method || 'GET').toUpperCase();
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method) && state.csrfToken) {
    opts.headers['X-CSRF-Token'] = state.csrfToken;
  }
  return fetch(url, opts);
}

function escapeHtml(text) {
  if (!text) return '';
  return String(text)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

function formatInlineMarkdown(text) {
  if (!text) return '';
  return text
    // Replace LaTeX math notation like $\text{PM}_{2.5}$ with readable subscript
    .replace(/\$\\text\{PM\}_\{2\.5\}\$/gi, 'PM<sub>2.5</sub>')
    .replace(/\$\\text\{PM\}_\{10\}\$/gi, 'PM<sub>10</sub>')
    .replace(/\$\\text\{CO\}_2\\text\{e\}\$/gi, 'CO<sub>2</sub>e')
    .replace(/\$\\text\{CO\}_2\$/gi, 'CO<sub>2</sub>')
    .replace(/\$([^\$]+)\$/g, '$1')
    // Bold: **text** or __text__
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/__(.+?)__/g, '<strong>$1</strong>')
    // Italic: *text* (when surrounded by spaces or punctuation, not asterisks)
    .replace(/(^|\s)\*([^\*\s][^\*]*?[^\*\s])\*(\s|[.,!?:;]|$)/g, '$1<em>$2</em>$3')
    // Inline code: `code`
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    // Clean any stray asterisks left alone
    .replace(/(^|\s)\*(\s|$)/g, '$1•$2');
}

function renderSimpleMarkdown(md) {
  if (!md) return '';

  // 1. Pre-process text: normalize linebreaks
  let text = String(md).replace(/\r\n/g, '\n').replace(/\r/g, '\n');

  // Convert inline bullet separators to newlines (multi-pass for robustness)
  // Pass 1: after sentence-ending punctuation
  text = text.replace(/([.?!;:])\s*\*\s+([A-Z\u0900-\u097F\u0A00-\u0A7F])/g, '$1\n* $2');
  // Pass 2: any remaining inline "word * Word" pattern (but not at line start)
  text = text.replace(/([^\n])\s+\*\s+([A-Z\u0900-\u097F\u0A00-\u0A7F])/g, '$1\n* $2');
  // Normalize 3+ consecutive blank lines to 2
  text = text.replace(/\n{3,}/g, '\n\n');

  // 2. Escape raw HTML tags for XSS protection
  const safe = escapeHtml(text);

  // 3. Process line by line
  const lines = safe.split('\n');
  const htmlOut = [];
  let inList = false;

  for (let i = 0; i < lines.length; i++) {
    const rawLine = lines[i];
    const trimmed = rawLine.trim();

    if (!trimmed) {
      if (inList) {
        htmlOut.push('</ul>');
        inList = false;
      }
      continue;
    }

    // Horizontal rule
    if (trimmed === '---' || trimmed === '***' || trimmed === '___') {
      if (inList) { htmlOut.push('</ul>'); inList = false; }
      htmlOut.push('<hr class="markdown-hr">');
      continue;
    }

    // Headings
    if (trimmed.startsWith('#### ')) {
      if (inList) { htmlOut.push('</ul>'); inList = false; }
      htmlOut.push(`<h5 class="markdown-h5">${formatInlineMarkdown(trimmed.slice(5))}</h5>`);
      continue;
    }
    if (trimmed.startsWith('### ')) {
      if (inList) { htmlOut.push('</ul>'); inList = false; }
      htmlOut.push(`<h4 class="markdown-h4">${formatInlineMarkdown(trimmed.slice(4))}</h4>`);
      continue;
    }
    if (trimmed.startsWith('## ')) {
      if (inList) { htmlOut.push('</ul>'); inList = false; }
      htmlOut.push(`<h3 class="markdown-h3">${formatInlineMarkdown(trimmed.slice(3))}</h3>`);
      continue;
    }
    if (trimmed.startsWith('# ')) {
      if (inList) { htmlOut.push('</ul>'); inList = false; }
      htmlOut.push(`<h3 class="markdown-h3">${formatInlineMarkdown(trimmed.slice(2))}</h3>`);
      continue;
    }

    // Blockquote (&gt;)
    if (trimmed.startsWith('&gt; ')) {
      if (inList) { htmlOut.push('</ul>'); inList = false; }
      htmlOut.push(`<blockquote class="markdown-quote">${formatInlineMarkdown(trimmed.slice(5))}</blockquote>`);
      continue;
    }

    // Bullet lists: starts with * , - , • 
    const bulletMatch = trimmed.match(/^(\*|-|•)\s+(.*)$/);
    if (bulletMatch) {
      if (!inList) {
        htmlOut.push('<ul class="markdown-list">');
        inList = true;
      }
      htmlOut.push(`<li>${formatInlineMarkdown(bulletMatch[2])}</li>`);
      continue;
    }

    // Numbered list items
    const numMatch = trimmed.match(/^(\d+)\.\s+(.*)$/);
    if (numMatch) {
      if (inList) { htmlOut.push('</ul>'); inList = false; }
      htmlOut.push(`<div class="markdown-step"><span class="step-badge-num">${numMatch[1]}.</span> <span class="step-text">${formatInlineMarkdown(numMatch[2])}</span></div>`);
      continue;
    }

    // Standard paragraph
    if (inList) {
      htmlOut.push('</ul>');
      inList = false;
    }

    htmlOut.push(`<p>${formatInlineMarkdown(trimmed)}</p>`);
  }

  if (inList) {
    htmlOut.push('</ul>');
  }

  return htmlOut.join('');
}

// ===================================================================
// AUDIO ACCESSIBILITY & TEXT-TO-SPEECH (SPEECH SYNTHESIS)
// ===================================================================
const SpeechManager = {
  currentUtterance: null,
  activeButton: null,

  speak(text, buttonElement) {
    if (!('speechSynthesis' in window)) {
      alert('Text-to-speech audio is not supported in this browser.');
      return;
    }

    // Toggle stop if clicking active speaking button
    if (window.speechSynthesis.speaking && this.activeButton === buttonElement) {
      this.stop();
      return;
    }

    this.stop();

    // Strip HTML and symbols for clean spoken narrative
    const cleanText = String(text || '')
      .replace(/<[^>]*>/g, ' ')
      .replace(/[*#_~`>•\\]/g, ' ')
      .replace(/PM2\.5/gi, 'PM 2.5')
      .replace(/PM10/gi, 'PM 10')
      .replace(/CO2e/gi, 'C O 2 equivalent')
      .replace(/µg\/m³/gi, 'micrograms per cubic meter')
      .replace(/m³\/h/gi, 'cubic meters per hour')
      .replace(/\s+/g, ' ')
      .trim();

    if (!cleanText) return;

    const utterance = new SpeechSynthesisUtterance(cleanText);
    this.currentUtterance = utterance;
    this.activeButton = buttonElement;

    // Detect language code
    const lang = state.language || 'en';
    if (lang === 'hi') {
      utterance.lang = 'hi-IN';
    } else if (lang === 'pa') {
      utterance.lang = 'pa-IN';
    } else {
      utterance.lang = 'en-IN';
    }

    // Assign appropriate voice if browser has voices loaded
    const voices = window.speechSynthesis.getVoices();
    if (voices && voices.length > 0) {
      const match = voices.find(v => v.lang && (v.lang.startsWith(utterance.lang) || v.lang.includes(lang)));
      if (match) utterance.voice = match;
    }

    utterance.rate = 0.95; // Clear and measured pace

    if (buttonElement) {
      buttonElement.classList.add('audio-playing');
      const label = buttonElement.querySelector('.audio-btn-label');
      if (label) {
        label.textContent = (I18N[lang] || I18N.en).stopAudio || 'Stop';
      }
    }

    utterance.onend = () => this.resetButton();
    utterance.onerror = () => this.resetButton();

    window.speechSynthesis.speak(utterance);
  },

  stop() {
    if ('speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    this.resetButton();
  },

  resetButton() {
    if (this.activeButton) {
      this.activeButton.classList.remove('audio-playing');
      const label = this.activeButton.querySelector('.audio-btn-label');
      if (label) {
        const lang = state.language || 'en';
        label.textContent = (I18N[lang] || I18N.en).listenAudio || 'Listen';
      }
      this.activeButton = null;
    }
    this.currentUtterance = null;
  }
};

// ===================================================================
// I18N MULTI-LINGUAL DICTIONARIES (ENGLISH, HINDI, PUNJABI)
// ===================================================================
const I18N = {
  en: {
    appTitle: "VayuShield AI",
    appTagline: "Understand Your Air. Protect Your Home. Change Your Neighbourhood.",
    appTourBtn: "App Guide",
    tabHome: "HOME",
    tabAirPulse: "1. AIR PULSE",
    tabHomeShield: "2. HOME SHIELD",
    tabImpactLab: "3. IMPACT LAB",
    tabCommunityAction: "4. COMMUNITY ACTION",
    assistantBtn: "AI Assistant",
    listenAudio: "Listen",
    stopAudio: "Stop",
    homeBadge: "AI-Powered Clean Air Intelligence Platform",
    homeHeroTitle: "Breathe Safer. Protect Your Home. Empower Your Community.",
    homeHeroSubtitle: "VayuShield AI transforms raw Indian CPCB ground telemetry into personalized indoor protection, scientific habit swaps, and community clean-air action.",
    homeCheckAqiBtn: "Check Live AQI",
    homeExploreAirPulseBtn: "Air Pulse Telemetry",
    homeSetupShieldBtn: "Home Shield Setup",
    homeAskAiBtn: "Ask AI Assistant",
    quickCheckerTitle: "Check Live Air Quality In 1-Click",
    quickCheckerDesc: "Click any city or choose from the dropdown to instantly view official CPCB ground metrics and health safety guidance.",
    recalculateImpact: "Recalculate Impact",
    saveScenario: "Save Scenario",
    explainWithGemini: "Explain with Gemini",
    updateAirShieldPlan: "Update AirShield Plan",
    revokeClearProfile: "Revoke & Clear Profile",
    advisoryTitle: "General Precautionary Health Guidance",
    routineTitle: "Personalized 24-Hour AirShield Routine",
    welcomeTitle: "Welcome to VayuShield AI",
    welcomeSubtitle: "Winter Smog & Air-Pollution Intelligence Platform",
    tourHeading: "How VayuShield AI Helps Each User & Community:",
    tourDesc: "Unlike traditional apps that only say 'wear a mask', VayuShield connects real atmospheric sensors to actionable household and community clean-air solutions.",
    step1Title: "📡 1. Air Pulse (Real-Time AQI)",
    step1Desc: "Pick your city from the top dropdown to see official CPCB ground measurements, 24-hour forecasts, and inversion alerts.",
    step2Title: "🏠 2. Home Shield (Family Protection)",
    step2Desc: "Calculate your room air purifier CADR requirement and receive a personalized 24-hour schedule tailored to your family.",
    step3Title: "⚗️ 3. Impact Lab (Choice Simulator)",
    step3Desc: "Simulate daily habits (metro transit, carpooling, LPG cooking) to see exactly how much PM2.5, CO2e, and money (₹) you save.",
    step4Title: "🤝 4. Community Action (RWAs)",
    step4Desc: "Coordinate society anti-smog drives, track leaf-waste diversion, and synthesize formal 7-day RWA action plans.",
    step5Title: "🔊 5. Audio Accessibility",
    step5Desc: "Click the 🔊 'Listen' button on any recommendation or assistant answer to hear it read aloud in English, Hindi, or Punjabi.",
    quickSetupTitle: "Set Up Your Profile (Optional):",
    startExploringBtn: "Start Exploring 🚀",
    listenToPlan: "Listen to Plan",
    listenToExplanation: "Listen to Explanation",
    listenToBrief: "Listen to Action Brief"
  },
  hi: {
    appTitle: "वायुशील्ड AI",
    appTagline: "अपनी हवा को समझें। अपने घर को सुरक्षित रखें। अपने पड़ोस को बदलें।",
    appTourBtn: "ऐप गाइड",
    tabHome: "होम",
    tabAirPulse: "1. वायु पल्स (AQI)",
    tabHomeShield: "2. होम शील्ड",
    tabImpactLab: "3. इम्पैक्ट लैब",
    tabCommunityAction: "4. समुदाय एक्शन",
    assistantBtn: "AI सहायक",
    listenAudio: "सुनें",
    stopAudio: "रोकें",
    homeBadge: "AI-संचालित स्वच्छ वायु इंटेलिजेंस प्लेटफॉर्म",
    homeHeroTitle: "सुरक्षित सांस लें। अपने घर की रक्षा करें। अपने समुदाय को सशक्त बनाएं।",
    homeHeroSubtitle: "वायुशील्ड AI भारतीय CPCB सरकारी ग्राउंड डेटा को व्यक्तिगत घरेलू सुरक्षा, आदतों में सुधार और सामुदायिक स्वच्छ-हवा एक्शन में बदलता है।",
    homeCheckAqiBtn: "लाइव AQI जांचें",
    homeExploreAirPulseBtn: "वायु पल्स टेलीमेट्री",
    homeSetupShieldBtn: "होम शील्ड सेटअप",
    homeAskAiBtn: "AI से पूछें",
    quickCheckerTitle: "1-क्लिक में लाइव वायु गुणवत्ता जांचें",
    quickCheckerDesc: "किसी भी शहर पर क्लिक करें या ड्रॉपडाउन से चुनें और तुरंत आधिकारिक CPCB रीडिंग और स्वास्थ्य सुरक्षा सलाह देखें।",
    recalculateImpact: "प्रभाव की गणना करें",
    saveScenario: "परिदृश्य सहेजें",
    explainWithGemini: "Gemini से समझें",
    updateAirShieldPlan: "योजना अपडेट करें",
    revokeClearProfile: "प्रोफ़ाइल साफ़ करें",
    advisoryTitle: "सामान्य निवारक स्वास्थ्य सलाह",
    routineTitle: "व्यक्तिगत 24-घंटे एयरशील्ड दिनचर्या",
    welcomeTitle: "वायुशील्ड AI में आपका स्वागत है",
    welcomeSubtitle: "सर्दियों के स्मॉग और वायु प्रदूषण से सुरक्षा का इंटेलिजेंस प्लेटफॉर्म",
    tourHeading: "वायुशील्ड AI आपकी और आपके समुदाय की कैसे मदद करता है:",
    tourDesc: "पारंपरिक ऐप्स केवल 'मास्क पहनें' कहते हैं; वायुशील्ड वास्तविक वायु गुणवत्ता डेटा को व्यक्तिगत सुरक्षा और सामुदायिक समाधानों से जोड़ता है।",
    step1Title: "📡 1. वायु पल्स (लाइव AQI)",
    step1Desc: "ऊपर दिए गए ड्रॉपडाउन से अपना शहर चुनें और CPCB सरकारी सेंसर और 24-घंटे का वायु गुणवत्ता पूर्वानुमान देखें।",
    step2Title: "🏠 2. होम शील्ड (पारिवारिक सुरक्षा)",
    step2Desc: "अपने कमरे के अनुसार एयर प्यूरीफायर की क्षमता (CADR) मापें और 24-घंटे का व्यक्तिगत वेंटिलेशन टाइमलाइन प्राप्त करें।",
    step3Title: "⚗️ 3. इम्पैक्ट लैब (बचत सिम्युलेटर)",
    step3Desc: "कारपूल, मेट्रो या स्वच्छ ईंधन चुनकर देखें कि आप हर महीने कितना प्रदूषण (PM2.5, CO2) रोकते हैं और कितने रुपये (₹) बचाते हैं।",
    step4Title: "🤝 4. समुदाय एक्शन (सोसायटी व RWA)",
    step4Desc: "अपनी हाउसिंग सोसायटी जोड़ें, पत्तियां जलाने से रोकें और AI से 7-दिवसीय स्वच्छ-हवा कार्ययोजना (Action Brief) बनाएं।",
    step5Title: "🔊 5. ऑडियो सहायता (सुनने की सुविधा)",
    step5Desc: "जो लोग पढ़ नहीं सकते, वे किसी भी सुझाव के पास 🔊 'सुनें' बटन दबाकर पूरी सलाह हिंदी या पंजाबी में सुन सकते हैं।",
    quickSetupTitle: "अपनी प्रोफ़ाइल दर्ज करें (वैकल्पिक):",
    startExploringBtn: "शुरू करें 🚀",
    listenToPlan: "योजना सुनें",
    listenToExplanation: "व्याख्या सुनें",
    listenToBrief: "कार्ययोजना सुनें"
  },
  pa: {
    appTitle: "ਵਾਯੂਸ਼ੀਲਡ AI",
    appTagline: "ਆਪਣੀ ਹਵਾ ਨੂੰ ਸਮਝੋ। ਆਪਣੇ ਘਰ ਦੀ ਰੱਖਿਆ ਕਰੋ। ਆਪਣੇ ਆਂਢ-ਗੁਆਂਢ ਨੂੰ ਬਦਲੋ।",
    appTourBtn: "ਐਪ ਗਾਈਡ",
    tabHome: "ਹੋਮ",
    tabAirPulse: "1. ਏਅਰ ਪਲਸ (AQI)",
    tabHomeShield: "2. ਹੋਮ ਸ਼ੀਲਡ",
    tabImpactLab: "3. ਇੰਪੈਕਟ ਲੈਬ",
    tabCommunityAction: "4. ਕਮਿਊਨਿਟੀ ਐਕਸ਼ਨ",
    assistantBtn: "AI ਸਹਾਇਕ",
    listenAudio: "ਸੁਣੋ",
    stopAudio: "ਰੋਕੋ",
    homeBadge: "AI-ਸੰਚਾਲਿਤ ਸਵੱਛ ਹਵਾ ਇੰਟੈਲੀਜੈਂਸ ਪਲੇਟਫਾਰਮ",
    homeHeroTitle: "ਸੁਰੱਖਿਅਤ ਸਾਹ ਲਓ। ਆਪਣੇ ਘਰ ਦੀ ਰਾਖੀ ਕਰੋ। ਆਪਣੇ ਭਾਈਚਾਰੇ ਨੂੰ ਮਜ਼ਬੂਤ ਕਰੋ।",
    homeHeroSubtitle: "ਵਾਯੂਸ਼ੀਲਡ AI ਭਾਰਤੀ CPCB ਜ਼ਮੀਨੀ ਡਾਟਾ ਨੂੰ ਨਿੱਜੀ ਘਰੇਲੂ ਸੁਰੱਖਿਆ, ਵਿਗਿਆਨਕ ਸੁਧਾਰਾਂ ਅਤੇ ਭਾਈਚਾਰਕ ਸਵੱਛ ਹਵਾ ਕਾਰਜ ਵਿੱਚ ਬਦਲਦਾ ਹੈ।",
    homeCheckAqiBtn: "ਲਾਈਵ AQI ਜਾਂਚੋ",
    homeExploreAirPulseBtn: "ਏਅਰ ਪਲਸ ਡਾਟਾ",
    homeSetupShieldBtn: "ਹੋਮ ਸ਼ੀਲਡ ਸੈੱਟਅੱਪ",
    homeAskAiBtn: "AI ਤੋਂ ਪੁੱਛੋ",
    quickCheckerTitle: "1-ਕਲਿੱਕ ਵਿੱਚ ਲਾਈਵ ਹਵਾ ਗੁਣਵੱਤਾ ਜਾਂਚੋ",
    quickCheckerDesc: "ਕਿਸੇ ਵੀ ਸ਼ਹਿਰ 'ਤੇ ਕਲਿੱਕ ਕਰੋ ਅਤੇ ਤੁਰੰਤ ਅਧਿਕਾਰਤ CPCB ਰੀਡਿੰਗ ਅਤੇ ਸਿਹਤ ਸੁਰੱਖਿਆ ਸਲਾਹ ਦੇਖੋ।",
    recalculateImpact: "ਪ੍ਰਭਾਵ ਦੀ ਗਣਨਾ ਕਰੋ",
    saveScenario: "ਦ੍ਰਿਸ਼ ਸੰਭਾਲੋ",
    explainWithGemini: "Gemini ਨਾਲ ਸਮਝੋ",
    updateAirShieldPlan: "ਯੋਜਨਾ ਅਪਡੇਟ ਕਰੋ",
    revokeClearProfile: "ਪ੍ਰੋਫਾਈਲ ਸਾਫ਼ ਕਰੋ",
    advisoryTitle: "ਆਮ ਸਾਵਧਾਨੀ ਸਿਹਤ ਸਲਾਹ",
    routineTitle: "ਨਿੱਜੀ 24-ਘੰਟੇ ਏਅਰਸ਼ੀਲਡ ਰੁਟੀਨ",
    welcomeTitle: "ਵਾਯੂਸ਼ੀਲਡ AI ਵਿੱਚ ਤੁਹਾਡਾ ਸੁਆਗਤ ਹੈ",
    welcomeSubtitle: "ਸਰਦੀਆਂ ਦੇ ਧੂੰਏਂ ਅਤੇ ਹਵਾ ਪ੍ਰਦੂਸ਼ਣ ਤੋਂ ਸੁਰੱਖਿਆ ਦਾ ਪਲੇਟਫਾਰਮ",
    tourHeading: "ਵਾਯੂਸ਼ੀਲਡ AI ਤੁਹਾਡੀ ਅਤੇ ਤੁਹਾਡੇ ਭਾਈਚਾਰੇ ਦੀ ਕਿਵੇਂ ਮਦਦ ਕਰਦਾ ਹੈ:",
    tourDesc: "ਆਮ ਐਪਸ ਸਿਰਫ਼ 'ਮਾਸਕ ਪਾਓ' ਕਹਿੰਦੀਆਂ ਹਨ; ਵਾਯੂਸ਼ੀਲਡ ਅਸਲ ਹਵਾ ਗੁਣਵੱਤਾ ਡਾਟਾ ਨੂੰ ਨਿੱਜੀ ਸੁਰੱਖਿਆ ਅਤੇ ਸਾਂਝੇ ਹੱਲਾਂ ਨਾਲ ਜੋੜਦਾ ਹੈ।",
    step1Title: "📡 1. ਏਅਰ ਪਲਸ (ਲਾਈਵ AQI)",
    step1Desc: "ਉੱਪਰ ਦਿੱਤੇ ਡ੍ਰੌਪਡਾਊਨ ਤੋਂ ਆਪਣਾ ਸ਼ਹਿਰ ਚੁਣੋ ਅਤੇ CPCB ਸਰਕਾਰੀ ਸੈਂਸਰ ਅਤੇ 24-ਘੰਟੇ ਦੀ ਹਵਾ ਗੁਣਵੱਤਾ ਪੂਰਵ ਅਨੁਮਾਨ ਦੇਖੋ।",
    step2Title: "🏠 2. ਹੋਮ ਸ਼ੀਲਡ (ਪਰਿਵਾਰਕ ਸੁਰੱਖਿਆ)",
    step2Desc: "ਆਪਣੇ ਕਮਰੇ ਅਨੁਸਾਰ ਏਅਰ ਪਿਊਰੀਫਾਇਰ ਦੀ ਸਮਰੱਥਾ (CADR) ਮਾਪੋ ਅਤੇ 24-ਘੰਟੇ ਦਾ ਨਿੱਜੀ ਹਵਾਦਾਰੀ ਰੁਟੀਨ ਪ੍ਰਾਪਤ ਕਰੋ।",
    step3Title: "⚗️ 3. ਇੰਪੈਕਟ ਲੈਬ (ਬੱਚਤ ਸਿਮੂਲੇਟਰ)",
    step3Desc: "ਕਾਰਪੂਲਿੰਗ, ਮੈਟਰੋ ਜਾਂ ਸਾਫ਼ ਈਂਧਨ ਚੁਣ ਕੇ ਦੇਖੋ ਕਿ ਤੁਸੀਂ ਹਰ ਮਹੀਨੇ ਕਿੰਨਾ ਪ੍ਰਦੂਸ਼ਣ ਰੋਕਦੇ ਹੋ ਅਤੇ ਕਿੰਨੇ ਰੁਪਏ (₹) ਬਚਾਉਂਦੇ ਹੋ।",
    step4Title: "🤝 4. ਕਮਿਊਨਿਟੀ ਐਕਸ਼ਨ (ਸੋਸਾਇਟੀਆਂ)",
    step4Desc: "ਆਪਣੀ ਰਿਹਾਇਸ਼ੀ ਸੁਸਾਇਟੀ ਜੋੜੋ, ਪੱਤੇ ਸਾੜਨ ਤੋਂ ਰੋਕੋ ਅਤੇ AI ਨਾਲ 7-ਦਿਨਾਂ ਦੀ ਸਵੱਛ-ਹਵਾ ਕਾਰਜਯੋਜਨਾ ਬਣਾਓ।",
    step5Title: "🔊 5. ਆਡੀਓ ਸਹਾਇਤਾ (ਸੁਣਨ ਦੀ ਸਹੂਲਤ)",
    step5Desc: "ਜਿਹੜੇ ਲੋਕ ਪੜ੍ਹ ਨਹੀਂ ਸਕਦੇ, ਉਹ ਕਿਸੇ ਵੀ ਸਲਾਹ ਦੇ ਕੋਲ 🔊 'ਸੁਣੋ' ਬਟਨ ਦਬਾ ਕੇ ਪੂਰੀ ਸਲਾਹ ਪੰਜਾਬੀ ਜਾਂ ਹਿੰਦੀ ਵਿੱਚ ਸੁਣ ਸਕਦੇ ਹਨ।",
    quickSetupTitle: "ਆਪਣੀ ਪ੍ਰੋਫਾਈਲ ਦਰਜ ਕਰੋ (ਵਿਕਲਪਿਕ):",
    startExploringBtn: "ਸ਼ੁਰੂ ਕਰੋ 🚀",
    listenToPlan: "ਯੋਜਨਾ ਸੁਣੋ",
    listenToExplanation: "ਵਿਆਖਿਆ ਸੁਣੋ",
    listenToBrief: "ਕਾਰਜਯੋਜਨਾ ਸੁਣੋ"
  }
};

function applyLanguage(lang) {
  state.language = lang || 'en';
  const dict = I18N[state.language] || I18N.en;

  document.querySelectorAll('[data-i18n]').forEach(el => {
    const key = el.getAttribute('data-i18n');
    if (dict[key]) {
      el.textContent = dict[key];
    }
  });

  const tagline = document.querySelector('.brand-tagline');
  if (tagline && dict.appTagline) {
    tagline.textContent = dict.appTagline;
  }
}

function openWelcomeModal() {
  const modal = document.getElementById('welcomeTourModal');
  if (modal) {
    modal.classList.remove('hidden');
    modal.setAttribute('aria-hidden', 'false');
    const overlay = document.getElementById('drawerOverlay');
    if (overlay) overlay.classList.add('active');
  }
}

function closeWelcomeModal() {
  const modal = document.getElementById('welcomeTourModal');
  if (modal) {
    modal.classList.add('hidden');
    modal.setAttribute('aria-hidden', 'true');
    const overlay = document.getElementById('drawerOverlay');
    if (overlay) overlay.classList.remove('active');
    try { localStorage.setItem('vayushield_tour_seen', 'true'); } catch (e) {}
  }
}

// Initialization on DOM Content Loaded (Instant, Non-blocking)
document.addEventListener('DOMContentLoaded', () => {
  initEventListeners();
  initHomePage();
  applyLanguage(state.language);

  // Non-blocking asynchronous data loads (concurrent, fast initial display)
  fetchServerSessionId();
  loadCities();
  loadAirQuality(state.city);
  loadHouseholdProfile();
  loadImpactSwaps();
  loadCommunityGroups();
});

// ===================================================================
// HOME PORTAL & QUICK CHECKER LOGIC
// ===================================================================
function initHomePage() {
  document.querySelectorAll('.city-pill').forEach(pill => {
    pill.addEventListener('click', () => {
      const city = pill.getAttribute('data-city');
      selectQuickCity(city);
    });
  });
}

function selectQuickCity(cityName) {
  state.city = cityName;
  const citySelect = document.getElementById('citySelect');
  if (citySelect) citySelect.value = cityName;
  document.querySelectorAll('.city-pill').forEach(pill => {
    pill.classList.toggle('active', pill.getAttribute('data-city').toLowerCase() === cityName.toLowerCase());
  });
  loadAirQuality(cityName);
  updateAssistantContext();
}

function renderHomeQuickCheck(data) {
  const cityLabel = document.getElementById('homeAqiCityLabel');
  const valEl = document.getElementById('homeAqiVal');
  const catBadge = document.getElementById('homeAqiCatBadge');
  const domEl = document.getElementById('homeDominantPollutant');
  const sourceEl = document.getElementById('homeAqiSource');
  const healthEl = document.getElementById('homeAqiHealthText');

  if (!data) {
    if (valEl) valEl.innerText = '--';
    if (catBadge) catBadge.innerText = 'Unavailable';
    if (healthEl) healthEl.innerText = 'Air quality telemetry is currently unavailable. Please verify network connection or select another city.';
    return;
  }

  if (cityLabel) cityLabel.innerText = `${data.city} (${data.station_name || 'Ground Station'})`;
  if (valEl) {
    valEl.innerText = data.aqi !== null ? data.aqi : '--';
    if (data.category_color) valEl.style.color = data.category_color;
  }
  if (catBadge) {
    catBadge.innerText = data.category || 'Evaluating';
    if (data.category_color) catBadge.style.backgroundColor = data.category_color;
  }
  if (domEl) domEl.innerText = data.dominant_pollutant || 'PM2.5';
  if (sourceEl) sourceEl.innerText = data.provider || 'CPCB Telemetry';
  if (healthEl) {
    healthEl.innerText = data.health_advisory || 'Precautionary guidance based on active air quality observations.';
  }

  // Sync city pills
  document.querySelectorAll('.city-pill').forEach(pill => {
    pill.classList.toggle('active', pill.getAttribute('data-city').toLowerCase() === data.city.toLowerCase());
  });
}

function speakHomeHeroOverview(btn) {
  const lang = state.language || 'en';
  let speechText = '';
  if (lang === 'hi') {
    speechText = "वायुशील्ड एआई में आपका स्वागत है। यह प्लेटफॉर्म आपके शहर के वायु प्रदूषण और स्मॉग की सटीक जानकारी देता है। आप 1-क्लिक में अपने शहर का एक्यूआई देख सकते हैं, अपने घर के लिए एयर प्यूरीफायर और वेंटिलेशन शेड्यूल तय कर सकते हैं, प्रभाव सिम्युलेटर में बचत देख सकते हैं, और अपनी सोसायटी में प्रदूषण विरोधी कदम उठा सकते हैं।";
  } else if (lang === 'pa') {
    speechText = "ਵਾਯੂਸ਼ੀਲਡ ਏਆਈ ਵਿੱਚ ਤੁਹਾਡਾ ਸੁਆਗਤ ਹੈ। ਇਹ ਪਲੇਟਫਾਰਮ ਤੁਹਾਡੇ ਸ਼ਹਿਰ ਦੇ ਹਵਾ ਪ੍ਰਦੂਸ਼ਣ ਅਤੇ ਸਮੋਗ ਦੀ ਸਹੀ ਜਾਣਕਾਰੀ ਦਿੰਦਾ ਹੈ। ਤੁਸੀਂ 1-ਕਲਿੱਕ ਵਿੱਚ ਆਪਣੇ ਸ਼ਹਿਰ ਦਾ ਏਕਿਊਆਈ ਦੇਖ ਸਕਦੇ ਹੋ, ਘਰ ਲਈ ਏਅਰ ਪਿਊਰੀਫਾਇਰ ਸੈੱਟ ਕਰ ਸਕਦੇ ਹੋ, ਅਤੇ ਸੁਸਾਇਟੀ ਵਿੱਚ ਪ੍ਰਦੂਸ਼ਣ ਵਿਰੋਧੀ ਕਦਮ ਚੁੱਕ ਸਕਦੇ ਹੋ।";
  } else {
    speechText = "Welcome to VayuShield AI, your air pollution and winter smog intelligence platform. You can check live air quality for 17 Indian cities in one click, set up your personalized Home Shield with safe ventilation hours and purifier sizing, calculate emissions saved in Impact Lab, and collaborate with your neighbourhood community.";
  }
  SpeechManager.speak(speechText, btn);
}

function speakHomeAqiStatus(btn) {
  const city = state.city || 'Delhi';
  const aqi = state.airQuality ? state.airQuality.aqi : '--';
  const cat = state.airQuality ? state.airQuality.category : 'Unknown';
  const healthText = document.getElementById('homeAqiHealthText') ? document.getElementById('homeAqiHealthText').innerText : '';
  const lang = state.language || 'en';
  let speechText = '';
  if (lang === 'hi') {
    speechText = `${city} में वर्तमान वायु गुणवत्ता सूचकांक यानी एक्यूआई ${aqi} है, जो ${cat} श्रेणी में आता है। स्वास्थ्य सुरक्षा सलाह: ${healthText}`;
  } else if (lang === 'pa') {
    speechText = `${city} ਵਿੱਚ ਮੌਜੂਦਾ ਹਵਾ ਗੁਣਵੱਤਾ ਸੂਚਕਾਂਕ ਯਾਨੀ ਏਕਿਊਆਈ ${aqi} ਹੈ, ਜੋ ਕਿ ${cat} ਸ਼੍ਰੇਣੀ ਵਿੱਚ ਆਉਂਦਾ ਹੈ। ਸਿਹਤ ਸੁਰੱਖਿਆ ਸਲਾਹ: ${healthText}`;
  } else {
    speechText = `The current Air Quality Index for ${city} is ${aqi}, categorized as ${cat}. Immediate guidance: ${healthText}`;
  }
  SpeechManager.speak(speechText, btn);
}

async function loadCities() {
  try {
    const res = await apiFetch('/api/air-quality/cities');
    if (res.ok) {
      const cities = await res.json();
      const citySelect = document.getElementById('citySelect');
      if (citySelect && Array.isArray(cities) && cities.length > 0) {
        const currentVal = citySelect.value || state.city;
        citySelect.innerHTML = '';
        cities.forEach(c => {
          const opt = document.createElement('option');
          opt.value = c.city;
          opt.textContent = `${c.city} (${c.state})`;
          if (c.city.toLowerCase() === currentVal.toLowerCase()) {
            opt.selected = true;
          }
          citySelect.appendChild(opt);
        });
      }
    }
  } catch (err) {
    console.warn('Could not populate cities dynamically:', err);
  }
}

// Event Listeners
function initEventListeners() {
  // Navigation Tabs with WCAG 2.2 WAI-ARIA arrow-key navigation
  const tabButtons = Array.from(document.querySelectorAll('.tab-button'));
  tabButtons.forEach((btn, index) => {
    btn.addEventListener('click', () => {
      const tabId = btn.getAttribute('data-tab');
      switchTab(tabId);
    });

    btn.addEventListener('keydown', (e) => {
      let targetIndex = null;
      if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
        e.preventDefault();
        targetIndex = (index + 1) % tabButtons.length;
      } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
        e.preventDefault();
        targetIndex = (index - 1 + tabButtons.length) % tabButtons.length;
      } else if (e.key === 'Home') {
        e.preventDefault();
        targetIndex = 0;
      } else if (e.key === 'End') {
        e.preventDefault();
        targetIndex = tabButtons.length - 1;
      }

      if (targetIndex !== null) {
        const targetBtn = tabButtons[targetIndex];
        targetBtn.focus();
        switchTab(targetBtn.getAttribute('data-tab'));
      }
    });
  });

  // City Selector
  const citySelect = document.getElementById('citySelect');
  citySelect.addEventListener('change', (e) => {
    state.city = e.target.value;
    loadAirQuality(state.city);
    updateAssistantContext();
  });

  // Language Selector
  const langSelect = document.getElementById('langSelect');
  langSelect.addEventListener('change', (e) => {
    state.language = e.target.value;
    applyLanguage(state.language);
    updateAssistantContext();
    if (state.activeTab === 'home_shield') {
      loadHouseholdProfile();
    }
  });

  // App Guide / Welcome Modal Listeners
  const openTourBtn = document.getElementById('openWelcomeTourBtn');
  if (openTourBtn) {
    openTourBtn.addEventListener('click', () => openWelcomeModal());
  }

  const closeTourBtn = document.getElementById('closeWelcomeModalBtn');
  if (closeTourBtn) {
    closeTourBtn.addEventListener('click', () => closeWelcomeModal());
  }

  const welcomeStartBtn = document.getElementById('welcomeStartBtn');
  if (welcomeStartBtn) {
    welcomeStartBtn.addEventListener('click', () => {
      const nameInput = document.getElementById('welcomeUserNameInput');
      if (nameInput && nameInput.value.trim()) {
        try { localStorage.setItem('vayushield_user_name', nameInput.value.trim()); } catch (e) {}
      }
      closeWelcomeModal();
    });
  }

  // AI Assistant Drawer
  const openAssistantBtn = document.getElementById('openAssistantBtn');
  const closeAssistantBtn = document.getElementById('closeAssistantBtn');
  const drawer = document.getElementById('assistantDrawer');
  const overlay = document.getElementById('drawerOverlay');

  openAssistantBtn.addEventListener('click', () => toggleAssistant(true));
  closeAssistantBtn.addEventListener('click', () => toggleAssistant(false));
  overlay.addEventListener('click', () => {
    toggleAssistant(false);
    hideModals();
  });

  // Assistant Chat Form
  const assistantForm = document.getElementById('assistantChatForm');
  assistantForm.addEventListener('submit', handleAssistantSubmit);

  // Household Profile Form
  const householdForm = document.getElementById('householdForm');
  householdForm.addEventListener('submit', handleHouseholdFormSubmit);

  const clearProfileBtn = document.getElementById('clearProfileBtn');
  if (clearProfileBtn) {
    clearProfileBtn.addEventListener('click', handleClearHouseholdProfile);
  }

  // Global Escape key dismisses modals and drawer (WCAG 2.2 keyboard interaction)
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      hideModals();
      toggleAssistant(false);
    }
  });

  // CADR Inputs live recalculate
  ['roomLength', 'roomWidth', 'roomHeight', 'purifierCadr'].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('input', updateCadrCalculation);
  });

  // Impact Lab Controls
  const swapSelect = document.getElementById('habitSwapSelect');
  swapSelect.addEventListener('change', (e) => {
    state.selectedSwapId = e.target.value;
    updateSwapDetails();
    recalculateImpact();
  });

  const unitsSlider = document.getElementById('monthlyUnitsSlider');
  const unitsInput = document.getElementById('monthlyUnitsInput');
  unitsSlider.addEventListener('input', (e) => {
    unitsInput.value = e.target.value;
    document.getElementById('sliderUnitsVal').innerText = e.target.value;
    recalculateImpact();
  });
  unitsInput.addEventListener('input', (e) => {
    unitsSlider.value = e.target.value;
    document.getElementById('sliderUnitsVal').innerText = e.target.value;
    recalculateImpact();
  });

  document.getElementById('calculateImpactBtn').addEventListener('click', recalculateImpact);
  document.getElementById('explainWithAiBtn').addEventListener('click', explainImpactWithAi);
  document.getElementById('saveScenarioBtn').addEventListener('click', saveImpactScenario);

  // Category filter pills
  document.querySelectorAll('#impactCategoryFilters .pill-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('#impactCategoryFilters .pill-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      filterSwapsByCategory(btn.getAttribute('data-cat'));
    });
  });

  // Community Controls
  const groupSelect = document.getElementById('communityGroupSelect');
  groupSelect.addEventListener('change', (e) => {
    state.selectedGroupId = parseInt(e.target.value, 10);
    loadGroupLedgerAndActions(state.selectedGroupId);
  });

  document.getElementById('generateActionBriefBtn').addEventListener('click', generateRwaBrief);
  document.getElementById('openCreateGroupModalBtn').addEventListener('click', () => showModal('createGroupModal'));
  document.getElementById('closeGroupModalBtn').addEventListener('click', () => hideModal('createGroupModal'));
  document.getElementById('cancelGroupModalBtn').addEventListener('click', () => hideModal('createGroupModal'));

  document.getElementById('openCreateActionModalBtn').addEventListener('click', () => showModal('createActionModal'));
  document.getElementById('closeActionModalBtn').addEventListener('click', () => hideModal('createActionModal'));
  document.getElementById('cancelActionModalBtn').addEventListener('click', () => hideModal('createActionModal'));

  document.getElementById('createGroupForm').addEventListener('submit', handleCreateGroupSubmit);
  document.getElementById('createActionForm').addEventListener('submit', handleCreateActionSubmit);
  document.getElementById('copyBriefBtn').addEventListener('click', copyBriefText);
}

// Tab Switching
function switchTab(tabId) {
  state.activeTab = tabId;
  document.querySelectorAll('.tab-button').forEach(btn => {
    const isTarget = btn.getAttribute('data-tab') === tabId;
    btn.classList.toggle('active', isTarget);
    btn.setAttribute('aria-selected', isTarget);
  });

  document.querySelectorAll('.tab-panel').forEach(panel => {
    panel.classList.remove('active');
  });

  const targetPanel = document.getElementById(
    tabId === 'home' ? 'panelHome' :
    tabId === 'air_pulse' ? 'panelAirPulse' :
    tabId === 'home_shield' ? 'panelHomeShield' :
    tabId === 'impact_lab' ? 'panelImpactLab' : 'panelCommunity'
  );
  if (targetPanel) targetPanel.classList.add('active');

  updateAssistantContext();
}

// Assistant Drawer Toggle
function toggleAssistant(open) {
  const drawer = document.getElementById('assistantDrawer');
  const overlay = document.getElementById('drawerOverlay');
  if (open) {
    drawer.classList.add('open');
    drawer.setAttribute('aria-hidden', 'false');
    overlay.classList.add('active');
    updateAssistantContext();
    document.getElementById('assistantInput').focus();
  } else {
    drawer.classList.remove('open');
    drawer.setAttribute('aria-hidden', 'true');
    overlay.classList.remove('active');
  }
}

function updateAssistantContext() {
  const badge = document.getElementById('assistantContextBadge');
  const aqiStr = state.airQuality && state.airQuality.aqi ? `AQI: ${state.airQuality.aqi}` : '';
  const tabName = state.activeTab.replace('_', ' ').toUpperCase();
  badge.innerText = `Context: ${tabName} (${state.city} ${aqiStr})`.trim();

  // Update quick prompt chips based on active tab
  const chipsContainer = document.getElementById('quickPromptChips');
  chipsContainer.innerHTML = '';

  const chipOptions = {
    home: [
      'How does VayuShield AI protect my family from smog?',
      'How do I check live AQI and health safety for my city?',
      'What are the 4 workspaces in VayuShield AI?'
    ],
    air_pulse: [
      'Is it safe for children to play outside right now?',
      'Which mask standard (N95 vs FFP2) is recommended today?',
      'Why does PM2.5 spike during winter nights?'
    ],
    home_shield: [
      'What is the ideal window opening time today?',
      'How do I calculate air purifier CADR for my bedroom?',
      'Are DIY Corsi-Rosenthal box fans safe?'
    ],
    impact_lab: [
      'How does carpooling reduce local winter inversion smog?',
      'What is the financial payback of switching to induction cooking?',
      'Explain the difference between tailpipe PM2.5 and ambient AQI.'
    ],
    community: [
      'How do we enforce an anti-leaf burning patrol in our RWA?',
      'What notice should our society post on WhatsApp about smog?',
      'How can our society reduce school gate vehicle idling?'
    ]
  };

  const currentChips = chipOptions[state.activeTab] || chipOptions.home;
  currentChips.forEach(text => {
    const chip = document.createElement('button');
    chip.className = 'chip-btn';
    chip.innerText = text;
    chip.addEventListener('click', () => {
      document.getElementById('assistantInput').value = text;
      handleAssistantSubmit(new Event('submit'));
    });
    chipsContainer.appendChild(chip);
  });
}

// ===================================================================
// TAB 1: AIR PULSE DATA HANDLERS
// ===================================================================
async function loadAirQuality(city) {
  try {
    const res = await apiFetch(`/api/air-quality/current?city=${encodeURIComponent(city)}`);
    if (!res.ok) throw new Error('Air quality data unavailable');
    const data = await res.json();
    state.airQuality = data;

    renderAirPulse(data);
    renderHomeQuickCheck(data);

    // Fetch Forecast
    const fRes = await apiFetch(`/api/air-quality/forecast?latitude=${data.latitude}&longitude=${data.longitude}`);
    if (fRes.ok) {
      const fData = await fRes.json();
      state.forecast = fData;
      renderForecast(fData);
    }

    // Refresh Home Shield workspace if open
    loadHouseholdWorkspace(false);

  } catch (err) {
    console.error('Air quality load error:', err);
    state.airQuality = null;
    renderHomeQuickCheck(null);
    document.getElementById('stationName').innerText = 'Sensor data temporarily unavailable';
    document.getElementById('sourceProvider').innerText = 'Data not loaded';
    document.getElementById('observedTime').innerText = 'No observation loaded';
    const aqiEl = document.getElementById('aqiNumber');
    if (aqiEl) {
      aqiEl.innerText = '--';
      aqiEl.style.color = '';
    }
    const headingEl = document.getElementById('aqiCardHeading');
    if (headingEl) headingEl.innerText = 'DATA UNAVAILABLE';
    const naqiDetailEl = document.getElementById('naqiStatusDetail');
    if (naqiDetailEl) naqiDetailEl.innerText = 'Unable to fetch air quality telemetry from remote providers.';
    const freshnessBadge = document.getElementById('dataFreshnessBadge');
    if (freshnessBadge) {
      freshnessBadge.className = 'badge';
      freshnessBadge.innerText = 'DATA UNAVAILABLE';
    }
    const catTag = document.getElementById('aqiCategoryTag');
    if (catTag) {
      catTag.innerText = 'Not yet classified';
      catTag.style.backgroundColor = '';
    }
    const scaleEl = document.getElementById('aqiScaleLabel');
    if (scaleEl) scaleEl.innerText = '--';
    const dominantEl = document.getElementById('dominantPollutant');
    if (dominantEl) dominantEl.innerText = '--';
    const advisoryEl = document.getElementById('healthAdvisoryText');
    if (advisoryEl) advisoryEl.innerText = 'Air quality data is currently unavailable. Please check your network connection or try selecting a different city.';
    const grid = document.getElementById('pollutantsGrid');
    if (grid) grid.innerHTML = '<div class="text-sm text-slate-400 p-4">No pollutant telemetry available.</div>';
    const fContainer = document.getElementById('forecastTrendContainer');
    if (fContainer) fContainer.innerHTML = '<div class="text-sm text-slate-400 p-4">No forecast projection available.</div>';
  }
}

function renderAirPulse(data) {
  document.getElementById('stationName').innerText = data.station_name || `${data.city} Monitoring Station`;
  document.getElementById('sourceProvider').innerText = data.provider;
  document.getElementById('sourceLink').href = data.source_url;

  const headingEl = document.getElementById('aqiCardHeading');
  const naqiDetailEl = document.getElementById('naqiStatusDetail');
  const freshnessBadge = document.getElementById('dataFreshnessBadge');
  const scaleEl = document.getElementById('aqiScaleLabel');

  const isFresh = Boolean(data.is_fresh);
  const dataAgeStr = data.data_age_minutes != null ? `${Math.round(data.data_age_minutes)}m old` : 'stale';

  const isCpcbSource = (data.source_type === 'official_cpcb' || (data.provider && data.provider.includes('CPCB')));
  const isCached = Boolean(data.is_cached || data.source_type === 'cached');

  if (data.source_type === 'unavailable' || data.aqi === null) {
    if (headingEl) headingEl.innerText = 'DATA UNAVAILABLE';
    freshnessBadge.className = 'badge';
    freshnessBadge.innerText = 'DATA UNAVAILABLE';
    if (scaleEl) scaleEl.innerText = '--';
  } else if (data.is_official_cpcb_naqi && isFresh && !isCached) {
    if (headingEl) headingEl.innerText = 'OFFICIAL CPCB NATIONAL AIR QUALITY INDEX (NAQI)';
    freshnessBadge.className = 'badge badge-fresh';
    freshnessBadge.innerText = 'OFFICIAL CPCB NAQI — FRESH';
    if (naqiDetailEl) naqiDetailEl.innerText = 'Verified 24h/8h Regulatory Average (>=16h Completeness)';
    if (scaleEl) scaleEl.innerText = '/ 500 (Official CPCB NAQI)';
  } else if (data.is_official_cpcb_naqi && !isFresh && !isCached) {
    if (headingEl) headingEl.innerText = 'OFFICIAL CPCB NAQI (STALE OBSERVATION)';
    freshnessBadge.className = 'badge badge-stale';
    freshnessBadge.innerText = `OFFICIAL CPCB NAQI — STALE (${dataAgeStr})`;
    if (naqiDetailEl) naqiDetailEl.innerText = `Stale CPCB Regulatory Observation (${dataAgeStr} — not real-time)`;
    if (scaleEl) scaleEl.innerText = '/ 500 (Official CPCB NAQI - Stale)';
  } else if (isCpcbSource && !isCached) {
    // Distinct state: CPCB measurement source without official NAQI regulatory eligibility established
    if (headingEl) headingEl.innerText = 'CPCB STATION DATA — INDICATIVE, NOT OFFICIAL NAQI';
    freshnessBadge.className = isFresh ? 'badge badge-fresh' : 'badge badge-stale';
    freshnessBadge.innerText = isFresh ? 'CPCB TELEMETRY — INDICATIVE' : `CPCB TELEMETRY — STALE (${dataAgeStr})`;
    if (naqiDetailEl) naqiDetailEl.innerText = 'Ground CPCB Telemetry (Indicative Sub-Index; regulatory 24h/8h averaging not established)';
    if (scaleEl) scaleEl.innerText = '/ 500 (Indicative Ground Index)';
  } else if (data.source_type === 'monitoring_station' && !isCached) {
    if (headingEl) headingEl.innerText = 'MONITORING STATION AIR QUALITY INDICATOR';
    freshnessBadge.className = isFresh ? 'badge badge-fresh' : 'badge badge-stale';
    freshnessBadge.innerText = isFresh ? 'MONITORING STATION INDICATOR — FRESH' : `MONITORING STATION INDICATOR — STALE (${dataAgeStr})`;
    if (naqiDetailEl) naqiDetailEl.innerText = 'Indicative Ground Telemetry (Unverified 24h Averaging - Not Official CPCB NAQI)';
    if (scaleEl) scaleEl.innerText = '/ 500 (Indicative Ground Index)';
  } else if (data.source_type === 'model_forecast' && !isCached) {
    if (headingEl) headingEl.innerText = 'MODEL-DERIVED POLLUTION INDICATOR';
    freshnessBadge.className = isFresh ? 'badge badge-model' : 'badge badge-stale';
    freshnessBadge.innerText = isFresh ? 'ATMOSPHERIC MODEL PROJECTION' : `MODEL PROJECTION (${dataAgeStr})`;
    if (naqiDetailEl) naqiDetailEl.innerText = 'Chemical Transport Model Projection (Indicative - Not Ground Station AQI)';
    if (scaleEl) scaleEl.innerText = '/ 500 (Model Indicative)';
  } else {
    // True cached reading
    if (headingEl) headingEl.innerText = 'CACHED OBSERVATION';
    freshnessBadge.className = 'badge badge-cached';
    freshnessBadge.innerText = `CACHED OBSERVATION (${dataAgeStr})`;
    if (naqiDetailEl) naqiDetailEl.innerText = `Cached Station Reading (${dataAgeStr})`;
    if (scaleEl) scaleEl.innerText = data.is_official_cpcb_naqi ? '/ 500 (Official CPCB - Cached)' : '/ 500 (Indicative Index - Cached)';
  }

  // Dynamically reflect naqi_status
  if (data.naqi_status && naqiDetailEl) {
    const statusMap = {
      'official_cpcb_naqi': 'Official CPCB NAQI (Verified 24h/8h Averaging, >=16h Completeness)',
      'instantaneous_ground_estimate': 'Instantaneous Ground Telemetry (Unverified 24h Averaging - Not Official NAQI)',
      'partial_parameter_estimate': 'Partial Parameter Estimate (<3 Pollutants Available)',
      'indicative_subindex_no_particulate': 'Indicative Gaseous Sub-index (Particulate Missing)',
      'stale_station_reading': 'Stale Station Telemetry (>6h old)',
      'model_forecast_indicative': 'Atmospheric Model Projection (Indicative Only)'
    };
    if (statusMap[data.naqi_status]) {
      naqiDetailEl.innerText = statusMap[data.naqi_status];
    }
  }

  const isModel = data.source_type === 'model_forecast';
  const timeLabel = isModel ? 'Forecast Valid' : 'Observed';
  const dateObj = new Date(data.forecast_valid_time || data.observed_at);
  const ageDetail = isModel
    ? (data.forecast_lead_minutes != null && data.forecast_lead_minutes > 0
        ? ` (+${Math.round(data.forecast_lead_minutes)}m lead)`
        : (data.data_age_minutes != null ? ` (${Math.round(data.data_age_minutes)}m old)` : ''))
    : (data.data_age_minutes != null ? ` (${Math.round(data.data_age_minutes)}m ago)` : '');
  document.getElementById('observedTime').innerText = `${timeLabel}: ${dateObj.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}${ageDetail}`;
  announceToScreenReader(`Air quality updated for ${data.city}: AQI is ${data.aqi !== null ? data.aqi : 'unavailable'}, category ${data.category}, dominant pollutant ${data.dominant_pollutant || 'PM2.5'}.`);

  // AQI Value & Category
  const aqiEl = document.getElementById('aqiNumber');
  aqiEl.innerText = data.aqi !== null ? data.aqi : '--';
  aqiEl.style.color = data.category_color;

  const catTag = document.getElementById('aqiCategoryTag');
  catTag.innerText = data.category;
  catTag.style.backgroundColor = data.category_color;

  document.getElementById('dominantPollutant').innerText = data.dominant_pollutant || 'PM2.5';
  document.getElementById('healthAdvisoryText').innerText = data.health_advisory;

  // Pollutants Breakdown
  const grid = document.getElementById('pollutantsGrid');
  grid.innerHTML = '';

  data.pollutants.forEach(p => {
    const card = document.createElement('div');
    card.className = 'pollutant-card';
    card.innerHTML = `
      <div class="pollutant-header">
        <span class="pollutant-name">${escapeHtml(p.name)}</span>
        <span class="badge" style="background: ${p.sub_index ? 'rgba(0, 229, 179, 0.15)' : 'rgba(255,255,255,0.05)'}">${escapeHtml(p.category || 'Normal')}</span>
      </div>
      <div>
        <span class="pollutant-val">${p.value}</span>
        <span class="pollutant-unit">${escapeHtml(p.unit)}</span>
      </div>
      <div class="pollutant-subindex">Sub-Index: <strong>${p.sub_index !== null ? p.sub_index : 'N/A'}</strong></div>
    `;
    grid.appendChild(card);
  });
}

function renderForecast(forecasts) {
  const container = document.getElementById('forecastTrendContainer');
  container.innerHTML = '';

  forecasts.slice(0, 24).forEach(item => {
    const col = document.createElement('div');
    col.className = 'forecast-hour-col';

    const hourStr = item.time.includes('T') ? item.time.split('T')[1].substring(0, 5) : item.time;
    // Honest model indicator: Use model sub-index or explicit PM2.5 concentration; no arbitrary multipliers
    const aqiVal = item.estimated_aqi !== null && item.estimated_aqi !== undefined
      ? item.estimated_aqi
      : (item.pm2_5 !== null && item.pm2_5 !== undefined ? `${Math.round(item.pm2_5)}` : '--');

    let invRisk = 'Moderate (Heuristic)';
    let invBg = 'rgba(245, 158, 11, 0.2)';
    let invColor = '#f59e0b';
    const hourInt = parseInt(hourStr.split(':')[0], 10);

    if (hourInt >= 6 && hourInt <= 9) {
      invRisk = 'Morning Inversion';
      invBg = 'rgba(244, 63, 94, 0.25)';
      invColor = '#f43f5e';
    } else if (hourInt >= 12 && hourInt <= 15) {
      invRisk = 'Midday Mixing';
      invBg = 'rgba(0, 229, 179, 0.25)';
      invColor = '#00e5b3';
    }

    col.innerHTML = `
      <span class="hour-label">${hourStr}</span>
      <span class="forecast-val">${aqiVal}</span>
      <span class="hour-inversion-badge" style="background: ${invBg}; color: ${invColor}">${invRisk}</span>
    `;
    container.appendChild(col);
  });
}

// ===================================================================
// TAB 2: HOME SHIELD DATA HANDLERS
// ===================================================================
async function loadHouseholdProfile() {
  try {
    const res = await apiFetch('/api/household/profile');
    if (res.ok) {
      const p = await res.json();
      document.getElementById('profileHouseholdSize').value = p.household_size;
      document.getElementById('profileCommuteMode').value = p.primary_commute_mode;
      document.getElementById('profileCommuteKm').value = p.daily_commute_km;
      document.getElementById('profileCookingFuel').value = p.cooking_fuel;
      document.getElementById('profileHasChildren').checked = p.has_children;
      document.getElementById('profileHasElderly').checked = p.has_elderly;
      document.getElementById('profileHasRespiratory').checked = p.has_respiratory_risk;
      const consentEl = document.getElementById('profileConsentGiven');
      if (consentEl) consentEl.checked = Boolean(p.consent_given);
      document.getElementById('roomLength').value = p.room_length_m;
      document.getElementById('roomWidth').value = p.room_width_m;
      document.getElementById('roomHeight').value = p.room_height_m;
      document.getElementById('purifierCadr').value = p.existing_purifier_cadr;
      updateCadrCalculation();
    }
  } catch (err) {
    console.warn('Could not load profile:', err);
  }
}

async function handleHouseholdFormSubmit(e) {
  e.preventDefault();
  const profile = getFormProfile();

  try {
    const res = await apiFetch('/api/household/profile', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(profile)
    });
    if (res.ok) {
      announceToScreenReader('Household profile updated successfully.');
      loadHouseholdWorkspace(true);
    }
  } catch (err) {
    console.error('Save profile failed:', err);
  }
}

async function handleClearHouseholdProfile() {
  if (!confirm('Revoke consent and delete all stored personal household profile data?')) return;
  try {
    const res = await apiFetch('/api/household/profile', { method: 'DELETE' });
    if (res.ok) {
      document.getElementById('profileHouseholdSize').value = 4;
      document.getElementById('profileCommuteKm').value = 15;
      document.getElementById('profileHasChildren').checked = false;
      document.getElementById('profileHasElderly').checked = false;
      document.getElementById('profileHasRespiratory').checked = false;
      const consentEl = document.getElementById('profileConsentGiven');
      if (consentEl) consentEl.checked = false;
      announceToScreenReader('Household profile cleared and consent revoked.');
      alert('Profile deleted and consent revoked successfully.');
      loadHouseholdWorkspace(false);
    }
  } catch (err) {
    console.error('Failed to clear profile:', err);
  }
}

function getFormProfile() {
  const consentEl = document.getElementById('profileConsentGiven');
  return {
    city: state.city,
    household_size: parseInt(document.getElementById('profileHouseholdSize').value, 10),
    daily_commute_km: parseFloat(document.getElementById('profileCommuteKm').value),
    primary_commute_mode: document.getElementById('profileCommuteMode').value,
    cooking_fuel: document.getElementById('profileCookingFuel').value,
    heating_fuel: 'none',
    room_length_m: parseFloat(document.getElementById('roomLength').value),
    room_width_m: parseFloat(document.getElementById('roomWidth').value),
    room_height_m: parseFloat(document.getElementById('roomHeight').value),
    existing_purifier_cadr: parseFloat(document.getElementById('purifierCadr').value) || 0,
    has_children: document.getElementById('profileHasChildren').checked,
    has_elderly: document.getElementById('profileHasElderly').checked,
    has_respiratory_risk: document.getElementById('profileHasRespiratory').checked,
    consent_given: consentEl ? consentEl.checked : false
  };
}

function updateCadrCalculation() {
  const l = parseFloat(document.getElementById('roomLength').value) || 4;
  const w = parseFloat(document.getElementById('roomWidth').value) || 3.5;
  const h = parseFloat(document.getElementById('roomHeight').value) || 3;
  const existingCadr = parseFloat(document.getElementById('purifierCadr').value) || 0;

  const area = (l * w).toFixed(1);
  const vol = (l * w * h).toFixed(1);
  const requiredCadr = (vol * 4.5).toFixed(0);
  const achievedAch = vol > 0 ? (existingCadr / vol).toFixed(1) : 0;

  let badgeColor = '#94a3b8';
  let badgeText = 'No Purifier';

  if (existingCadr > 0) {
    if (achievedAch >= 4.5) {
      badgeColor = '#00e5b3';
      badgeText = 'Adequate (4.5+ ACH)';
    } else if (achievedAch >= 2.5) {
      badgeColor = '#f59e0b';
      badgeText = 'Marginal (2.5 - 4.4 ACH)';
    } else {
      badgeColor = '#f43f5e';
      badgeText = 'Undersized (&lt; 2.5 ACH)';
    }
  }

  const container = document.getElementById('cadrResults');
  container.innerHTML = `
    <div class="cadr-status-badge" style="background: rgba(255,255,255,0.1); color: ${badgeColor}; border: 1px solid ${badgeColor}">${badgeText}</div>
    <div class="cadr-stat-row"><span>Room Floor Area:</span> <strong>${area} m²</strong></div>
    <div class="cadr-stat-row"><span>Room Volume:</span> <strong>${vol} m³</strong></div>
    <div class="cadr-stat-row"><span>Required CADR (4.5 ACH):</span> <strong style="color: var(--brand-teal)">${requiredCadr} m³/h</strong></div>
    <div class="cadr-stat-row"><span>Your Achieved ACH:</span> <strong>${achievedAch} ACH</strong></div>
  `;
}

async function loadHouseholdWorkspace(triggerAi) {
  const profile = getFormProfile();
  try {
    const res = await apiFetch(`/api/household/airshield-workspace?language=${state.language}&include_ai_plan=${triggerAi}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(profile)
    });

    if (!res.ok) return;
    const data = await res.json();

    // Render Timeline
    const timelineContainer = document.getElementById('ventilationTimelineContainer');
    timelineContainer.innerHTML = '';
    data.ventilation_timeline.slice(0, 12).forEach(slot => {
      const item = document.createElement('div');
      item.className = 'timeline-slot-card';
      item.style.borderLeftColor = slot.status_color;
      item.innerHTML = `
        <div class="slot-time-col">${escapeHtml(slot.time_label)}</div>
        <div class="slot-content-col">
          <div class="slot-rec-title">${escapeHtml(slot.recommendation)}</div>
          <div class="slot-rationale">${escapeHtml(slot.rationale)}</div>
        </div>
        <div class="badge" style="background: ${slot.status_color}22; color: ${slot.status_color}">${escapeHtml(slot.thermal_inversion_risk)} Inversion</div>
      `;
      timelineContainer.appendChild(item);
    });

    // Render Hacks
    const hacksGrid = document.getElementById('indoorHacksGrid');
    hacksGrid.innerHTML = '';
    data.practical_hacks.forEach(h => {
      const hEl = document.createElement('div');
      hEl.className = 'hack-item';
      hEl.innerHTML = `
        <div class="hack-title">${escapeHtml(h.title)}</div>
        <div class="hack-impact">${escapeHtml(h.impact)}</div>
        <div class="hack-action">${escapeHtml(h.action)}</div>
      `;
      hacksGrid.appendChild(hEl);
    });

    // Render AI Routine if present
    const routineContent = document.getElementById('personalizedRoutineContent');
    const badge = document.getElementById('aiAttributionBadgeRoutine');
    if (data.ai_personalized_plan) {
      routineContent.innerHTML = renderSimpleMarkdown(data.ai_personalized_plan);
      if (data.ai_metadata && data.ai_metadata.model_used) {
        badge.innerText = `Answered by ${data.ai_metadata.model_used} · ${(data.ai_metadata.latency_ms / 1000).toFixed(2)}s`;
      }
    } else if (triggerAi && data.ai_metadata && data.ai_metadata.status === 'error') {
      routineContent.innerHTML = `
        <div class="health-advisory-box" style="border-color: #f59e0b">
          <p><strong>GenAI Plan Unavailable:</strong> ${escapeHtml(data.ai_metadata.error || 'Configure GEMINI_API_KEY to synthesize custom routines.')}</p>
        </div>
      `;
    }

  } catch (err) {
    console.error('Household workspace load error:', err);
  }
}

// ===================================================================
// TAB 3: IMPACT LAB DATA HANDLERS
// ===================================================================
async function loadImpactSwaps() {
  try {
    const res = await apiFetch('/api/impact/swaps');
    if (!res.ok) return;
    state.swaps = await res.json();

    const select = document.getElementById('habitSwapSelect');
    select.innerHTML = '';
    state.swaps.forEach(s => {
      const opt = document.createElement('option');
      opt.value = s.swap_id;
      opt.innerText = s.title;
      select.appendChild(opt);
    });

    if (state.swaps.length > 0) {
      state.selectedSwapId = state.swaps[0].swap_id;
      updateSwapDetails();
      recalculateImpact();
    }

    loadSavedScenarios();

  } catch (err) {
    console.error('Impact swaps load error:', err);
  }
}

function filterSwapsByCategory(category) {
  const select = document.getElementById('habitSwapSelect');
  select.innerHTML = '';
  const filtered = category === 'all' ? state.swaps : state.swaps.filter(s => s.category === category);

  filtered.forEach(s => {
    const opt = document.createElement('option');
    opt.value = s.swap_id;
    opt.innerText = s.title;
    select.appendChild(opt);
  });

  if (filtered.length > 0) {
    state.selectedSwapId = filtered[0].swap_id;
    updateSwapDetails();
    recalculateImpact();
  }
}

function updateSwapDetails() {
  const swap = state.swaps.find(s => s.swap_id === state.selectedSwapId);
  if (!swap) return;

  document.getElementById('swapDescriptionBox').innerHTML = `
    <strong>Alternative:</strong> ${escapeHtml(swap.alternative_name)} replaces ${escapeHtml(swap.baseline_name)}.<br>
    <span style="font-size: 0.76rem; color: var(--text-dim)">Source: ${escapeHtml(swap.source_citation)} (${swap.source_year})</span>
  `;

  document.getElementById('sliderUnitsLabel').innerText = `Monthly Quantity (${swap.unit_label})`;
  document.getElementById('monthlyUnitsSlider').value = swap.default_monthly_units;
  document.getElementById('monthlyUnitsInput').value = swap.default_monthly_units;
  document.getElementById('sliderUnitsVal').innerText = swap.default_monthly_units;
}

async function recalculateImpact() {
  const swapId = state.selectedSwapId;
  const units = parseFloat(document.getElementById('monthlyUnitsInput').value) || 100;
  const customFuel = parseFloat(document.getElementById('userFuelPrice').value) || null;

  try {
    const res = await apiFetch('/api/impact/calculate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        swap_id: swapId,
        monthly_units: units,
        user_fuel_price_inr: customFuel,
        city: state.city
      })
    });

    if (!res.ok) return;
    const result = await res.json();
    renderImpactResults(result);

  } catch (err) {
    console.error('Recalculate impact error:', err);
  }
}

function renderImpactResults(r) {
  document.getElementById('metricCo2eMonth').innerText = r.co2e_avoided_kg_month.toLocaleString();
  document.getElementById('metricCo2eYear').innerText = `${r.co2e_avoided_kg_year.toLocaleString()} kg / year`;

  document.getElementById('metricPm25Month').innerText = r.pm25_avoided_g_month.toLocaleString();
  document.getElementById('metricPm25Year').innerText = `${r.pm25_avoided_g_year.toLocaleString()} grams / year`;

  document.getElementById('metricInrMonth').innerText = r.inr_saved_month.toLocaleString();
  document.getElementById('metricInrYear').innerText = `₹${r.inr_saved_year.toLocaleString()} / year`;

  // Before vs After Table
  const tbody = document.getElementById('comparisonTableBody');
  tbody.innerHTML = `
    <tr>
      <td>CO2e Emissions</td>
      <td>${r.baseline_co2e_kg} kg</td>
      <td>${r.alternative_co2e_kg} kg</td>
      <td style="color: var(--brand-teal); font-weight: 700">-${r.co2e_avoided_kg_month} kg</td>
    </tr>
    <tr>
      <td>Direct PM2.5 Emitted</td>
      <td>${r.baseline_pm25_g} g</td>
      <td>${r.alternative_pm25_g} g</td>
      <td style="color: var(--brand-cyan); font-weight: 700">-${r.pm25_avoided_g_month} g</td>
    </tr>
    <tr>
      <td>Direct Cost (Fuel/Fare)</td>
      <td>₹${r.baseline_cost_inr.toLocaleString()}</td>
      <td>₹${r.alternative_cost_inr.toLocaleString()}</td>
      <td style="color: var(--brand-mint); font-weight: 700">-₹${r.inr_saved_month.toLocaleString()}</td>
    </tr>
  `;

  document.getElementById('uncertaintyBadgeRow').innerHTML = `
    <strong>Scientific Uncertainty:</strong> ${escapeHtml(r.uncertainty)}<br>
    <em>${escapeHtml(r.scientific_disclaimer)}</em>
  `;
}

async function explainImpactWithAi() {
  const container = document.getElementById('impactAiExplanationContent');
  const badge = document.getElementById('aiAttributionBadgeImpact');
  container.innerHTML = '<div class="spinner"></div><p>Synthesizing contextual impact explanation with Gemini...</p>';

  const swapId = state.selectedSwapId;
  const units = parseFloat(document.getElementById('monthlyUnitsInput').value) || 100;

  try {
    const res = await apiFetch('/api/impact/explain', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        swap_id: swapId,
        monthly_units: units,
        city: state.city,
        language: state.language
      })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail ? (typeof err.detail === 'string' ? err.detail : err.detail.message) : 'AI failed');
    }

    const data = await res.json();
    container.innerHTML = renderSimpleMarkdown(data.content);
    badge.classList.remove('hidden');
    document.getElementById('aiModelUsedImpact').innerText = `${data.metadata.model_used} · ${(data.metadata.latency_ms / 1000).toFixed(2)}s`;

  } catch (err) {
    container.innerHTML = `<div class="health-advisory-box" style="border-color: #f43f5e"><p><strong>AI Explanation Unavailable:</strong> ${escapeHtml(err.message)}</p></div>`;
  }
}

async function saveImpactScenario() {
  const swapId = state.selectedSwapId;
  const units = parseFloat(document.getElementById('monthlyUnitsInput').value) || 100;

  try {
    const res = await apiFetch('/api/impact/save', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        swap_id: swapId,
        activity_quantity: units,
        city: state.city,
        notes: `Simulated for ${state.city}`
      })
    });
    if (res.ok) {
      loadSavedScenarios();
      announceToScreenReader('Scenario successfully saved to your session records.');
      alert('Scenario successfully saved to your session records (recomputed authoritatively by backend)!');
    }
  } catch (err) {
    console.error('Save scenario error:', err);
  }
}

async function loadSavedScenarios() {
  try {
    const res = await apiFetch('/api/impact/saved');
    if (!res.ok) return;
    const items = await res.json();

    document.getElementById('savedScenariosCount').innerText = `${items.length} Scenarios`;
    const container = document.getElementById('savedScenariosList');
    container.innerHTML = '';

    if (items.length === 0) {
      container.innerHTML = '<p class="placeholder-text" style="grid-column: 1/-1">No saved scenarios yet. Use the simulator above to save your sustainable habit targets.</p>';
      return;
    }

    items.forEach(sc => {
      const card = document.createElement('div');
      card.className = 'card';
      card.style.marginBottom = '0';
      card.innerHTML = `
        <div class="card-header">
          <strong>${escapeHtml(sc.habit_id.replace(/_/g, ' ').toUpperCase())}</strong>
          <button class="btn btn-outline btn-sm" onclick="deleteScenario(${sc.id})" aria-label="Delete scenario ${sc.id}">&times;</button>
        </div>
        <div style="font-size: 0.8rem">
          <div>Quantity: <strong>${sc.activity_quantity}</strong></div>
          <div style="color: var(--brand-teal)">CO2e Saved: <strong>${sc.co2e_avoided_kg_month} kg/mo</strong></div>
          <div style="color: var(--brand-cyan)">PM2.5 Avoided: <strong>${sc.pm25_avoided_g_month} g/mo</strong></div>
          <div>Expense Saved: <strong>₹${sc.inr_saved_month.toLocaleString()}</strong></div>
        </div>
      `;
      container.appendChild(card);
    });

  } catch (err) {
    console.error('Saved scenarios load error:', err);
  }
}

async function deleteScenario(id) {
  try {
    const res = await apiFetch(`/api/impact/saved/${id}`, {
      method: 'DELETE',
    });
    if (res.ok) {
      announceToScreenReader('Scenario deleted.');
      loadSavedScenarios();
    }
  } catch (err) {
    console.error('Delete scenario error:', err);
  }
}

// ===================================================================
// TAB 4: COMMUNITY ACTION DATA HANDLERS
// ===================================================================
async function loadCommunityGroups() {
  try {
    const res = await apiFetch('/api/community/groups');
    if (!res.ok) return;
    state.communityGroups = await res.json();

    const select = document.getElementById('communityGroupSelect');
    select.innerHTML = '';

    if (state.communityGroups.length === 0) {
      const opt = document.createElement('option');
      opt.value = '';
      opt.innerText = '-- No Community Groups Registered --';
      select.appendChild(opt);
      state.selectedGroupId = null;
      renderCommunityEmptyState();
      return;
    }

    state.communityGroups.forEach(g => {
      const opt = document.createElement('option');
      opt.value = g.id;
      const tag = g.is_demo ? ' [DEMO - Read Only]' : '';
      opt.innerText = `${g.name} (${g.city})${tag}`;
      select.appendChild(opt);
    });

    state.selectedGroupId = state.communityGroups[0].id;
    loadGroupLedgerAndActions(state.selectedGroupId);

  } catch (err) {
    console.error('Community groups load error:', err);
  }
}

function renderCommunityEmptyState() {
  const container = document.getElementById('communityActionsList');
  if (container) {
    container.innerHTML = `
      <div class="placeholder-text" style="padding: 24px; text-align: center;">
        <p style="font-weight: 600; font-size: 1rem; color: #fff; margin-bottom: 8px;">No Community Groups Active</p>
        <p style="color: var(--text-muted); max-width: 500px; margin: 0 auto 16px auto;">
          This installation starts with a clean database. No fictional groups are auto-created.
          Click <strong>"+ Register Community Group"</strong> above to start an initiative,
          or load sample demonstration data to explore features.
        </p>
        <button class="btn btn-outline btn-sm" onclick="loadDemoCommunityDataset()">
          Load Demonstration Dataset
        </button>
      </div>
    `;
  }
  document.getElementById('ledgerTotalActions').innerText = '0';
  document.getElementById('ledgerCompletedActions').innerText = '0';
  document.getElementById('ledgerLeafWasteKg').innerText = '0';
  document.getElementById('ledgerTripsSaved').innerText = '0';
}

async function loadDemoCommunityDataset() {
  try {
    const res = await apiFetch('/api/community/seed-demo', { method: 'POST' });
    if (res.ok) {
      announceToScreenReader('Demonstration community dataset provisioned.');
      await loadCommunityGroups();
    }
  } catch (err) {
    console.error('Failed to load demo dataset:', err);
  }
}

async function loadGroupLedgerAndActions(groupId) {
  try {
    // 1. Fetch Ledger
    const lRes = await apiFetch(`/api/community/groups/${groupId}/ledger`);
    if (lRes.ok) {
      const ledger = await lRes.json();
      document.getElementById('ledgerTotalActions').innerText = ledger.total_actions;
      document.getElementById('ledgerCompletedActions').innerText = ledger.completed_actions;
      document.getElementById('ledgerLeafWasteKg').innerText = ledger.estimated_leaf_waste_saved_kg.toLocaleString();
      document.getElementById('ledgerTripsSaved').innerText = ledger.estimated_vehicle_trips_saved.toLocaleString();
    }

    // 2. Fetch Tasks
    const aRes = await apiFetch(`/api/community/groups/${groupId}/actions`);
    if (aRes.ok) {
      const actions = await aRes.json();
      renderCommunityActions(actions);
    }

  } catch (err) {
    console.error('Group details load error:', err);
  }
}

function renderCommunityActions(actions) {
  const container = document.getElementById('communityActionsList');
  container.innerHTML = '';

  if (actions.length === 0) {
    container.innerHTML = '<p class="placeholder-text">No action tasks currently logged for this community. Click "+ Add Action Task" above to assign an initiative.</p>';
    return;
  }

  actions.forEach(a => {
    const card = document.createElement('div');
    card.className = 'action-task-card';

    const statusPillClass = a.status === 'completed' ? 'status-completed' : (a.status === 'in_progress' ? 'status-in-progress' : 'status-pending');
    const isCompleted = a.status === 'completed';

    let verificationBadge = '';
    if (isCompleted) {
      if (a.verification_status === 'independently_verified' || a.is_legacy_historical) {
        verificationBadge = '<span style="color: #94a3b8; font-size: 0.75rem; font-weight: 500" title="Historical audit record preserved from earlier schema">Legacy historical record — not independently verifiable in this release</span>';
      } else if (a.verification_status === 'evidence_submitted') {
        verificationBadge = '<span style="color: var(--brand-cyan); font-size: 0.8rem; font-weight: 600">✓ Evidence Submitted</span>';
      } else {
        verificationBadge = '<span style="color: var(--brand-cyan); font-size: 0.8rem; font-weight: 600">✓ Completed (User Reported)</span>';
      }
    }

    card.innerHTML = `
      <div style="flex: 1">
        <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 4px">
          <span class="action-status-pill ${statusPillClass}">${a.status.replace('_', ' ')}</span>
          <span class="badge">${escapeHtml(a.category.replace('_', ' ').toUpperCase())}</span>
        </div>
        <div style="font-weight: 600; font-size: 0.95rem; color: #fff">${escapeHtml(a.title)}</div>
        <div style="font-size: 0.78rem; color: var(--text-muted); margin-top: 4px">
          Assigned to: <strong>${escapeHtml(a.responsible_person)}</strong> · Due: ${escapeHtml(a.due_date || 'Ongoing')}
        </div>
        ${a.evidence_notes ? `<div style="font-size: 0.75rem; color: #a1a1aa; margin-top: 4px; font-style: italic">Notes: ${escapeHtml(a.evidence_notes)}</div>` : ''}
      </div>
      <div>
        ${!isCompleted ? `<button class="btn btn-outline btn-sm" onclick="markActionCompleted(${a.id})">Mark Completed</button>` : verificationBadge}
      </div>
    `;
    container.appendChild(card);
  });
}

async function markActionCompleted(actionId) {
  const notes = prompt("Enter completion notes or evidence (leave blank if none):", "");
  if (notes === null) return; // User cancelled prompt

  try {
    const res = await apiFetch(`/api/community/actions/${actionId}/status`, {
      method: 'PATCH',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        status: 'completed',
        evidence_notes: notes.trim() || 'Completed by community member',
        verification_status: 'user_reported'
      })
    });
    if (res.ok) {
      announceToScreenReader('Community task marked completed.');
      loadGroupLedgerAndActions(state.selectedGroupId);
    } else {
      const err = await res.json();
      alert(`Update failed: ${err.detail || 'Unauthorized'}`);
    }
  } catch (err) {
    console.error('Update action status error:', err);
  }
}

async function generateRwaBrief() {
  const group = state.communityGroups.find(g => g.id === state.selectedGroupId);
  if (!group) return;

  const viewerCard = document.getElementById('briefViewerCard');
  const content = document.getElementById('briefContent');
  const badge = document.getElementById('aiAttributionBadgeBrief');

  viewerCard.classList.remove('hidden');
  content.innerHTML = '<div class="spinner"></div><p>Drafting comprehensive Clean-Air Action Plan for your RWA using Gemini...</p>';

  try {
    const res = await apiFetch('/api/community/generate-brief', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        group_id: group.id,
        group_name: group.name,
        group_type: group.group_type,
        city: group.city,
        locality: group.locality,
        current_aqi: state.airQuality ? state.airQuality.aqi : null,
        priority_focus: ['Anti-leaf burning patrol', 'Carpooling clusters', 'Idling reduction at gates'],
        language: state.language
      })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail ? (typeof err.detail === 'string' ? err.detail : err.detail.message) : 'AI generation error');
    }

    const data = await res.json();
    content.innerHTML = renderSimpleMarkdown(data.content);
    document.getElementById('aiModelUsedBrief').innerText = `${data.metadata.model_used} · ${(data.metadata.latency_ms / 1000).toFixed(2)}s`;

  } catch (err) {
    content.innerHTML = `<div class="health-advisory-box" style="border-color: #f43f5e"><p><strong>Generation Error:</strong> ${escapeHtml(err.message)}</p></div>`;
  }
}

function copyBriefText() {
  const content = document.getElementById('briefContent').innerText;
  navigator.clipboard.writeText(content).then(() => {
    announceToScreenReader('Brief copied to clipboard.');
    alert('RWA Action Brief copied to clipboard!');
  });
}

// Modal Form Handlers
async function handleCreateGroupSubmit(e) {
  e.preventDefault();
  const payload = {
    name: document.getElementById('newGroupName').value,
    group_type: document.getElementById('newGroupType').value,
    city: document.getElementById('newGroupCity').value,
    locality: document.getElementById('newGroupLocality').value,
    description: document.getElementById('newGroupDesc').value
  };

  try {
    const res = await apiFetch('/api/community/groups', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload)
    });
    if (res.ok) {
      hideModal('createGroupModal');
      announceToScreenReader('Community group registered successfully.');
      await loadCommunityGroups();
    } else {
      const err = await res.json();
      alert(`Group creation failed: ${err.detail || 'Error'}`);
    }
  } catch (err) {
    console.error('Create group error:', err);
  }
}

async function handleCreateActionSubmit(e) {
  e.preventDefault();
  if (!state.selectedGroupId) return;

  const payload = {
    title: document.getElementById('newActionTitle').value,
    category: document.getElementById('newActionCategory').value,
    responsible_person: document.getElementById('newActionPerson').value,
    due_date: document.getElementById('newActionDueDate').value
  };

  try {
    const res = await apiFetch(`/api/community/groups/${state.selectedGroupId}/actions`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload)
    });
    if (res.ok) {
      hideModal('createActionModal');
      announceToScreenReader('Action task added successfully.');
      loadGroupLedgerAndActions(state.selectedGroupId);
    } else {
      const err = await res.json();
      alert(`Action creation failed: ${err.detail || 'Unauthorized'}`);
    }
  } catch (err) {
    console.error('Create action error:', err);
  }
}

let lastFocusedElement = null;

function trapModalFocus(modal) {
  const focusable = modal.querySelectorAll(
    'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
  );
  if (!focusable.length) return;
  const first = focusable[0];
  const last = focusable[focusable.length - 1];

  modal.onkeydown = function (e) {
    if (e.key === 'Tab') {
      if (e.shiftKey) {
        if (document.activeElement === first) {
          e.preventDefault();
          last.focus();
        }
      } else {
        if (document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    }
  };
}

function showModal(id) {
  lastFocusedElement = document.activeElement;
  const modal = document.getElementById(id);
  modal.classList.remove('hidden');
  modal.setAttribute('aria-hidden', 'false');
  document.getElementById('drawerOverlay').classList.add('active');
  trapModalFocus(modal);
  const firstInput = modal.querySelector('input, select, textarea, button');
  if (firstInput) firstInput.focus();
}

function hideModal(id) {
  const modal = document.getElementById(id);
  modal.classList.add('hidden');
  modal.setAttribute('aria-hidden', 'true');
  modal.onkeydown = null;
  document.getElementById('drawerOverlay').classList.remove('active');
  if (lastFocusedElement) {
    lastFocusedElement.focus();
    lastFocusedElement = null;
  }
}

function hideModals() {
  document.querySelectorAll('.modal-backdrop').forEach(m => {
    m.classList.add('hidden');
    m.setAttribute('aria-hidden', 'true');
    m.onkeydown = null;
  });
  document.getElementById('drawerOverlay').classList.remove('active');
  if (lastFocusedElement) {
    lastFocusedElement.focus();
    lastFocusedElement = null;
  }
}

// ===================================================================
// PERSISTENT AI ASSISTANT CHAT HANDLER
// ===================================================================
async function handleAssistantSubmit(e) {
  e.preventDefault();
  const input = document.getElementById('assistantInput');
  const userText = input.value.trim();
  if (!userText) return;

  input.value = '';

  // Append user message
  const chatContainer = document.getElementById('chatMessages');
  const userMsgEl = document.createElement('div');
  userMsgEl.className = 'chat-message user';
  userMsgEl.innerHTML = `<div class="message-bubble"><p>${escapeHtml(userText)}</p></div>`;
  chatContainer.appendChild(userMsgEl);

  // Append thinking indicator
  const thinkingEl = document.createElement('div');
  thinkingEl.className = 'chat-message assistant';
  thinkingEl.innerHTML = `<div class="message-bubble"><div class="spinner"></div><p style="margin-left: 8px; display: inline">Synthesizing science-grounded response...</p></div>`;
  chatContainer.appendChild(thinkingEl);
  chatContainer.scrollTop = chatContainer.scrollHeight;

  state.chatHistory.push({ role: 'user', content: userText });

  try {
    const res = await apiFetch('/api/assistant/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message: userText,
        city: state.city,
        current_aqi: state.airQuality ? state.airQuality.aqi : null,
        context_tab: state.activeTab,
        language: state.language,
        history: state.chatHistory.slice(-4)
      })
    });

    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail ? (typeof err.detail === 'string' ? err.detail : err.detail.message) : 'AI response error');
    }

    const data = await res.json();
    state.chatHistory.push({ role: 'assistant', content: data.content });

    const fallbackPill = data.metadata.fallback_used ? ' · Fallback used' : '';
    thinkingEl.innerHTML = `
      <div class="message-bubble">${renderSimpleMarkdown(data.content)}</div>
      <div class="message-footer-row">
        <div class="attribution-tag">${escapeHtml(data.metadata.model_used)} · ${(data.metadata.latency_ms / 1000).toFixed(2)}s${fallbackPill}</div>
        <div class="message-audio-controls">
          <button type="button" class="btn-audio-speak" onclick="SpeechManager.speak(this.closest('.chat-message').querySelector('.message-bubble').textContent, this)" title="Listen to this message">🔊 <span class="audio-btn-label">${(I18N[state.language] || I18N.en).listenAudio || 'Listen'}</span></button>
          <button type="button" class="btn-audio-stop" onclick="SpeechManager.stop()" title="Stop audio">⏹️ ${(I18N[state.language] || I18N.en).stopAudio || 'Stop'}</button>
        </div>
      </div>
    `;

  } catch (err) {
    thinkingEl.innerHTML = `
      <div class="message-bubble" style="border-color: #f43f5e">
        <p><strong>Assistant Error:</strong> ${escapeHtml(err.message)}</p>
      </div>
      <div class="attribution-tag" style="color: #f43f5e">Error in GenAI pipeline</div>
    `;
  }

  chatContainer.scrollTop = chatContainer.scrollHeight;
}

