// All words, English and Hindi side by side; Telugu is in words.te.ts. A missing one is a type error, so nothing stays untranslated.
import { createContext, useContext } from "react";
import { TE } from "./words.te";

export type Language = "en" | "hi" | "te";
export const LANGUAGES: { key: Language; name: string }[] = [{ key: "en", name: "English" }, { key: "hi", name: "हिन्दी" }, { key: "te", name: "తెలుగు" }];
export const isLanguage = (v: unknown): v is Language => LANGUAGES.some((l) => l.key === v);
const W = {
  // General
  loading: ["Loading", "लोड हो रहा है"], retry: ["Try again", "फिर से कोशिश करें"], close: ["Close", "बंद करें"], cancel: ["Cancel", "रद्द करें"], next: ["Continue", "आगे बढ़ें"],
  send: ["Send", "भेजें"], approve: ["Approve", "मंज़ूर करें"], reject: ["Reject", "नामंज़ूर करें"], reason: ["Reason", "कारण"], more_items: ["Show more", "और दिखाएँ"], open_settings: ["Open settings", "सेटिंग खोलें"],
  offline_note: ["No network. You see the last saved information.", "नेटवर्क नहीं है। यह पिछली सेव की गई जानकारी है।"], update_app: ["Please update the app from the store.", "कृपया स्टोर से ऐप अपडेट करें।"],
  // Tabs
  tab_home: ["Home", "होम"], tab_days: ["My days", "मेरे दिन"], tab_team: ["Team", "टीम"], tab_more: ["More", "और"],
  // Sign in
  sign_in: ["Sign in", "साइन इन"], employee_id: ["Employee ID", "कर्मचारी आईडी"], id_help: ["It is on your ID card. HR can tell you too.", "यह आपके आईडी कार्ड पर है। HR भी बता सकता है।"],
  get_code: ["Get a code", "कोड पाएँ"], have_code: ["I have a code from HR", "मेरे पास HR का कोड है"], enter_code: ["Enter your code", "अपना कोड डालें"],
  code_help: ["If your ID has an email, a 6-digit code was sent there. No email? Ask HR or your supervisor for an activation code.", "अगर आपकी आईडी में ईमेल है, तो 6 अंकों का कोड वहाँ भेजा गया है। ईमेल नहीं है? HR या सुपरवाइज़र से एक्टिवेशन कोड लें।"],
  code: ["Code", "कोड"], other_id: ["Use another ID or get a new code", "दूसरी आईडी डालें या नया कोड लें"],
  // Privacy notice
  privacy: ["Before you start", "शुरू करने से पहले"], privacy_1: ["Location: read only when you punch in or out. Never at any other time.", "लोकेशन: सिर्फ़ पंच इन या आउट के समय पढ़ी जाती है। और कभी नहीं।"],
  privacy_2: ["Selfie: taken when you punch, if your site needs it. It is compared with your face photo.", "सेल्फ़ी: पंच के समय ली जाती है, अगर आपकी साइट पर ज़रूरी हो। इसे आपकी चेहरे की फ़ोटो से मिलाया जाता है।"],
  privacy_3: ["Your supervisor and HR can see your attendance and the photos they must check.", "आपका सुपरवाइज़र और HR आपकी हाज़िरी और जाँच वाली फ़ोटो देख सकते हैं।"],
  privacy_4: ["Selfies and exact locations are deleted automatically after a set time.", "सेल्फ़ी और सही लोकेशन तय समय के बाद अपने आप मिट जाती हैं।"], privacy_5: ["Questions or a mistake? Talk to HR.", "सवाल या गलती? HR से बात करें।"], understood: ["I have read this", "मैंने पढ़ लिया"],
  // Home
  hello: ["Hello, {name}", "नमस्ते, {name}"], punch_in: ["Punch in", "पंच इन"], punch_out: ["Punch out", "पंच आउट"], instead_in: ["Punch in instead", "इसके बजाय पंच इन करें"], instead_out: ["Punch out instead", "इसके बजाय पंच आउट करें"],
  inside_since: ["In since {time}", "{time} से अंदर"], not_in: ["Not in yet", "अभी अंदर नहीं"], out_at: ["Out at {time}", "{time} पर बाहर"], today_total: ["{hours} worked today", "आज {hours} काम"], no_site: ["You have no work site today. Please ask HR.", "आज आपकी कोई साइट नहीं है। कृपया HR से पूछें।"],
  waiting_n: ["{n} waiting to be sent", "{n} भेजना बाकी"], refused_later: ["The punch {kind} of {time} was not accepted", "{time} का पंच {kind} स्वीकार नहीं हुआ"], refused_help: ["Punch again, or ask for a correction of this day.", "फिर से पंच करें, या इस दिन के सुधार की माँग करें।"],
  waiting_help: ["They are safe on this phone and go by themselves when there is network.", "ये इस फ़ोन में सुरक्षित हैं और नेटवर्क आते ही अपने आप चले जाएँगे।"], send_now: ["Send now", "अभी भेजें"],
  others_waiting: ["{n} punches of another person wait on this phone. They must sign in here to send them.", "इस फ़ोन पर किसी और के {n} पंच बाकी हैं। भेजने के लिए उन्हें यहाँ साइन इन करना होगा।"],
  add_face: ["Add your face photo", "अपनी चेहरे की फ़ोटो जोड़ें"], add_face_help: ["This site compares a selfie with it at every punch.", "यह साइट हर पंच पर सेल्फ़ी को इससे मिलाती है।"], face_waiting: ["Your face photo waits for approval. You can punch already.", "आपकी चेहरे की फ़ोटो मंज़ूरी का इंतज़ार कर रही है। आप अभी भी पंच कर सकते हैं।"],
  // Punching
  finding: ["Checking that you are at {site}", "देख रहे हैं कि आप {site} पर हैं"], finding_help: ["Stand near a window or outside for a faster result.", "जल्दी के लिए खिड़की के पास या बाहर खड़े हों।"], look: ["Look at the camera", "कैमरे की ओर देखें"], take: ["Take the selfie", "सेल्फ़ी लें"], turn_head: ["Now turn your head a little to one side", "अब अपना सिर थोड़ा एक तरफ़ घुमाएँ"], take_second: ["Take the second photo", "दूसरी फ़ोटो लें"], photo_of: ["Photo {n} of 2", "2 में से फ़ोटो {n}"],
  e_turn_needed: ["The second photo was not clear. Take both photos again.", "दूसरी फ़ोटो साफ़ नहीं थी। दोनों फ़ोटो फिर से लें।"], e_not_turned: ["Turn your head a little more in the second photo", "दूसरी फ़ोटो में सिर थोड़ा और घुमाएँ"],
  sending: ["Checking and sending", "जाँच और भेजा जा रहा है"], done_in: ["Punched in at {time}", "{time} पर पंच इन हुआ"], done_out: ["Punched out at {time}", "{time} पर पंच आउट हुआ"], done_review: ["Your supervisor will check this punch.", "आपका सुपरवाइज़र यह पंच जाँचेगा।"],
  saved: ["Saved on this phone at {time}", "{time} पर इस फ़ोन में सेव हुआ"], saved_help: ["There is no network. It is sent by itself, and your supervisor checks it.", "नेटवर्क नहीं है। यह अपने आप भेजा जाएगा और आपका सुपरवाइज़र जाँचेगा।"], ok: ["OK", "ठीक है"], not_done: ["Not punched {kind}", "पंच {kind} नहीं हुआ"], in: ["in", "इन"], out: ["out", "आउट"],
  save_failed: ["This phone could not save the punch. Free some storage and try again.", "यह फ़ोन पंच सेव नहीं कर सका। थोड़ी जगह खाली करें और फिर कोशिश करें।"], camera_needed: ["The camera is needed for the selfie.", "सेल्फ़ी के लिए कैमरा ज़रूरी है।"], camera_failed: ["The camera did not work. Close other camera apps and try again.", "कैमरा नहीं चला। दूसरे कैमरा ऐप बंद करके फिर कोशिश करें।"], allow_camera: ["Allow the camera", "कैमरे की अनुमति दें"],
  away: ["You are {far} from the middle of the site. The limit is {limit}.", "आप साइट के बीच से {far} दूर हैं। सीमा {limit} है।"], no_phone_help: ["If it still does not work, ask your supervisor to punch for you.", "फिर भी न हो तो सुपरवाइज़र से अपने लिए पंच करने को कहें।"],
  // Why a punch was refused. The names are the server's codes
  e_outside_site: ["You are outside your work site", "आप अपनी साइट के बाहर हैं"], e_weak_gps: ["The phone is not sure where you are. Go outside, turn on precise location, and try again.", "फ़ोन को आपकी सही जगह नहीं पता। बाहर जाएँ, सटीक लोकेशन चालू करें और फिर कोशिश करें।"], e_no_location: ["Turn on location and allow it for this app", "लोकेशन चालू करें और इस ऐप को अनुमति दें"],
  e_fake_location: ["A fake-location app is on. Turn it off and try again.", "नकली लोकेशन ऐप चालू है। उसे बंद करके फिर कोशिश करें।"], e_no_site: ["You have no work site today. Please ask HR.", "आज आपकी कोई साइट नहीं है। कृपया HR से पूछें।"], e_selfie_needed: ["This site needs a selfie with each punch", "इस साइट पर हर पंच के साथ सेल्फ़ी ज़रूरी है"],
  e_face_not_enrolled: ["Add your face photo first, then punch", "पहले अपनी चेहरे की फ़ोटो जोड़ें, फिर पंच करें"], e_face_mismatch: ["The selfie does not match your face photo. Try again in better light.", "सेल्फ़ी आपकी चेहरे की फ़ोटो से नहीं मिली। अच्छी रोशनी में फिर कोशिश करें।"], e_face_no_face: ["We could not see your face. Look at the camera in good light.", "आपका चेहरा नहीं दिखा। अच्छी रोशनी में कैमरे की ओर देखें।"],
  e_face_many_faces: ["There is more than one face. Only you should be in the photo.", "एक से ज़्यादा चेहरे हैं। फ़ोटो में सिर्फ़ आप होने चाहिए।"], e_bad_photo: ["This photo can't be read. Please take it again.", "यह फ़ोटो नहीं पढ़ी जा सकी। कृपया फिर से लें।"], e_face_bad_image: ["This photo can't be read. Please take it again.", "यह फ़ोटो नहीं पढ़ी जा सकी। कृपया फिर से लें।"],
  e_face_too_small: ["Hold the phone closer to your face", "फ़ोन को चेहरे के पास लाएँ"], e_face_blurred: ["The photo is blurred. Hold the phone still.", "फ़ोटो धुंधली है। फ़ोन को स्थिर रखें।"], e_face_turned: ["Look straight at the camera", "सीधे कैमरे की ओर देखें"], e_face_unavailable: ["The face check is not working now. Please try later.", "चेहरे की जाँच अभी नहीं चल रही। बाद में कोशिश करें।"],
  // Other errors
  e_offline: ["No network. Check the connection and try again.", "नेटवर्क नहीं है। कनेक्शन देखें और फिर कोशिश करें।"], e_server_error: ["The server has a problem. Please try again in a minute.", "सर्वर में दिक्कत है। एक मिनट बाद फिर कोशिश करें।"], e_signed_out: ["Please sign in again", "कृपया फिर से साइन इन करें"], e_wrong_code: ["The ID or code is not right, or the code has expired", "आईडी या कोड सही नहीं है, या कोड की समय-सीमा खत्म हो गई है"],
  e_too_many_tries: ["Too many tries. Please wait a few minutes.", "बहुत बार कोशिश हुई। कुछ मिनट रुकें।"], e_not_allowed: ["You don't have permission for this", "आपको इसकी अनुमति नहीं है"], e_phone_only: ["You signed in on another phone. Sign in here again.", "आपने दूसरे फ़ोन पर साइन इन किया है। यहाँ फिर से साइन इन करें।"], e_already_asked: ["You already asked for a correction of this day", "आप इस दिन के सुधार की माँग कर चुके हैं"],
  e_month_locked: ["This month is locked. Please ask HR.", "यह महीना लॉक है। कृपया HR से पूछें।"], e_already_decided: ["Somebody has already decided on this", "इस पर पहले ही फ़ैसला हो चुका है"], e_bad_times: ["Out must be after in, and at most 16 hours later", "आउट, इन के बाद और ज़्यादा से ज़्यादा 16 घंटे में होना चाहिए"], e_future: ["The times can't be in the future", "समय भविष्य का नहीं हो सकता"],
  e_too_old: ["This day is too long ago. Please ask HR.", "यह दिन बहुत पुराना है। कृपया HR से पूछें।"], e_wrong_day: ["This time belongs to another day's shift", "यह समय दूसरे दिन की शिफ़्ट का है"], e_invalid_input: ["Something is not filled in correctly", "कुछ सही नहीं भरा गया है"], e_not_found: ["This was not found", "यह नहीं मिला"], e_broken: ["A punch could not be sent. Ask for a correction.", "एक पंच नहीं भेजा जा सका। सुधार की माँग करें।"], e_id_reused: ["This punch was already sent", "यह पंच पहले ही भेजा जा चुका है"], e_unknown: ["Something went wrong. Please try again.", "कुछ गड़बड़ हुई। फिर कोशिश करें।"],
  // Face photo
  face_title: ["Your face photo", "आपकी चेहरे की फ़ोटो"], face_why: ["At each punch, the selfie is compared with this photo by the company's own server. It is used for attendance only.", "हर पंच पर कंपनी का अपना सर्वर सेल्फ़ी को इस फ़ोटो से मिलाता है। इसका इस्तेमाल सिर्फ़ हाज़िरी के लिए होता है।"], face_tips: ["Take off your helmet, mask and sunglasses. Stand in good light, alone.", "हेलमेट, मास्क और धूप का चश्मा उतारें। अच्छी रोशनी में अकेले खड़े हों।"],
  face_agree: ["I agree that my face is used for attendance", "मैं सहमत हूँ कि मेरे चेहरे का इस्तेमाल हाज़िरी के लिए हो"], face_start: ["Take the photo", "फ़ोटो लें"], face_sent: ["Sent. Your supervisor will approve it.", "भेज दी गई। आपका सुपरवाइज़र इसे मंज़ूर करेगा।"], face_none: ["No photo yet", "अभी कोई फ़ोटो नहीं"], face_pending: ["Waiting for approval", "मंज़ूरी बाकी"], face_approved: ["Approved", "मंज़ूर"], face_new: ["Take a new photo", "नई फ़ोटो लें"],
  face_remove: ["Delete my face photo", "मेरी चेहरे की फ़ोटो मिटाएँ"], face_remove_help: ["You take back your permission. Then you can't punch yourself at sites that check faces; your supervisor has to do it.", "आप अपनी अनुमति वापस लेते हैं। फिर चेहरा जाँचने वाली साइट पर आप खुद पंच नहीं कर सकेंगे; सुपरवाइज़र को करना होगा।"],
  // Days
  nothing_month: ["Nothing recorded in this month", "इस महीने कुछ दर्ज नहीं है"], earlier: ["Earlier month", "पिछला महीना"], later: ["Later month", "अगला महीना"], worked: ["{hours} worked", "{hours} काम"], no_punches: ["No punches on this day", "इस दिन कोई पंच नहीं"], late_by: ["Late by {n} minutes", "{n} मिनट देर"], by_person: ["By {name}: {reason}", "{name} द्वारा: {reason}"], decision_note: ["Reason: {note}", "कारण: {note}"],
  correct: ["Ask for a correction", "सुधार की माँग करें"], time_in: ["Time in", "आने का समय"], time_out: ["Time out", "जाने का समय"], time_help: ["24-hour time, like 09:00 or 18:30", "24 घंटे का समय, जैसे 09:00 या 18:30"], next_day: ["Went out on the next day", "अगले दिन गए"], correct_help: ["Your supervisor decides. The original punches stay in the record.", "फ़ैसला सुपरवाइज़र करेगा। असली पंच रिकॉर्ड में रहेंगे।"], asked: ["Sent to your supervisor", "सुपरवाइज़र को भेजा गया"], bad_time: ["Write the time like 09:00", "समय ऐसे लिखें: 09:00"],
  // Team
  team_in: ["{n} of {total} are in", "{total} में से {n} अंदर हैं"], search: ["Search by name or ID", "नाम या आईडी से खोजें"], nobody: ["Nobody found", "कोई नहीं मिला"], approvals: ["Approvals", "मंज़ूरी"], to_check: ["{n} to check", "{n} जाँचने हैं"], punch_for: ["Punch for {name}", "{name} के लिए पंच"], punch_for_help: ["Only for a missing or broken phone. The time is now, and everybody can see that you did it.", "सिर्फ़ तब, जब फ़ोन न हो या खराब हो। समय अभी का होगा और सबको दिखेगा कि आपने किया।"],
  punches: ["Punches", "पंच"], corrections: ["Corrections", "सुधार"], faces: ["Face photos", "चेहरे की फ़ोटो"], all_done: ["Nothing to check", "जाँचने को कुछ नहीं"], show_photo: ["Show the photo", "फ़ोटो दिखाएँ"], no_photo: ["No photo", "फ़ोटो नहीं है"], asks_for: ["Asks for {in} to {out}", "माँग: {in} से {out}"], on_record: ["On record: {in} to {out}", "रिकॉर्ड में: {in} से {out}"], face_check_help: ["Approve only if this is really the person", "तभी मंज़ूर करें जब यह सच में वही व्यक्ति हो"], m_away: ["{n} m from the middle of the site", "साइट के बीच से {n} मी"],
  // Leave
  leave: ["Leave", "छुट्टी"], leave_ask: ["Ask for leave", "छुट्टी माँगें"], leave_help: ["Your supervisor decides first, then HR.", "पहले आपका सुपरवाइज़र, फिर HR फ़ैसला करता है।"], no_leave: ["You have not asked for leave yet", "आपने अभी तक छुट्टी नहीं माँगी है"],
  days_left: ["{n} left", "{n} बाकी"], days_asked: ["{n} asked for", "{n} माँगी"], n_days: ["{n} days", "{n} दिन"], n_unpaid: ["{n} unpaid", "{n} बिना वेतन"], leave_kind: ["Kind of leave", "छुट्टी का प्रकार"], leave_kind_first: ["Choose the kind of leave first", "पहले छुट्टी का प्रकार चुनें"], leave_days: ["Days", "दिन"], calendar_help: ["Tap the first day, then the last day. For one day, tap once.", "पहला दिन दबाएँ, फिर आख़िरी दिन। एक दिन के लिए एक बार दबाएँ।"],
  full_day: ["Whole day", "पूरा दिन"], half_first: ["First half", "पहला आधा दिन"], half_second: ["Second half", "दूसरा आधा दिन"], working_days: ["{n} working days. Weekly offs and holidays are not counted.", "{n} कामकाजी दिन। साप्ताहिक छुट्टी और त्योहार नहीं गिने जाते।"],
  extra_days: ["{n} days more than you have", "आपके पास से {n} दिन ज़्यादा"], extra_help: ["You can still ask. HR decides whether these days are unpaid.", "आप फिर भी माँग सकते हैं। HR तय करेगा कि ये दिन बिना वेतन होंगे या नहीं।"], leave_reason_help: ["Only your supervisor and HR can read it.", "इसे सिर्फ़ आपका सुपरवाइज़र और HR पढ़ सकते हैं।"],
  take_back: ["Take back", "वापस लें"], take_back_sure: ["Take this request back?", "यह माँग वापस लें?"], take_back_help: ["HR has to agree. You then work again from {day}.", "HR की सहमति ज़रूरी है। फिर आप {day} से काम पर होंगे।"],
  l_manager: ["Waits for the supervisor", "सुपरवाइज़र के पास"], l_hr: ["Waits for HR", "HR के पास"], l_cancelled: ["Taken back", "वापस ली गई"], l_cancel_asked: ["Asked to take back", "वापसी माँगी"],
  balance_is: ["Balance: {n}", "बाकी: {n}"], wants_back: ["Wants to take back the leave from {day}", "{day} से छुट्टी वापस लेना चाहते हैं"], as_unpaid: ["Approve, {n} unpaid", "मंज़ूर, {n} बिना वेतन"], as_advance: ["Approve, {n} in advance", "मंज़ूर, {n} अग्रिम"],
  e_leave_overlap: ["You already have leave on one of these days", "इनमें से किसी दिन आपकी छुट्टी पहले से है"], e_no_working_days: ["There is no working day in these dates", "इन तारीख़ों में कोई कामकाजी दिन नहीं है"], e_too_far: ["This is too far ahead", "यह बहुत आगे की तारीख़ है"], e_no_leave_type: ["This kind of leave is not available", "यह छुट्टी उपलब्ध नहीं है"], e_no_half_day: ["A half day is only possible for one single day", "आधा दिन सिर्फ़ एक दिन के लिए हो सकता है"], e_bad_dates: ["These dates don't fit", "ये तारीख़ें सही नहीं हैं"], e_choose_extra: ["The balance is too small. Choose what happens with the rest.", "बाकी छुट्टी कम है। बचे दिनों के लिए चुनें।"], e_stand_in_note: ["The supervisor decides first. Do it on the website if they are away.", "पहले सुपरवाइज़र फ़ैसला करता है। वे न हों तो वेबसाइट पर करें।"],
  // Messages from the server
  m_punch_review: ["{name}'s punch needs a check", "{name} का पंच जाँचना है"], m_punch_assisted: ["{name} punched you {kind}", "{name} ने आपका पंच {kind} किया"], m_punch_decided_accepted: ["Your punch on {day} was accepted", "{day} का आपका पंच स्वीकार हुआ"], m_punch_decided_rejected: ["Your punch on {day} was rejected", "{day} का आपका पंच नामंज़ूर हुआ"], m_punch_missing: ["A punch is missing on {day}. Tap to correct it", "{day} को एक पंच छूटा है। सुधारने के लिए दबाएँ"],
  m_correction_new: ["{name} asks for a correction", "{name} ने सुधार माँगा है"], m_correction_decided_approved: ["Your correction for {day} was approved", "{day} का आपका सुधार मंज़ूर हुआ"], m_correction_decided_rejected: ["Your correction for {day} was rejected", "{day} का आपका सुधार नामंज़ूर हुआ"],
  m_face_new: ["{name} added a face photo. Please check it", "{name} ने चेहरे की फ़ोटो जोड़ी है। कृपया जाँचें"], m_face_decided_approved: ["Your face photo was approved", "आपकी चेहरे की फ़ोटो मंज़ूर हुई"], m_face_decided_rejected: ["Your face photo was not accepted. Please take a new one", "आपकी चेहरे की फ़ोटो स्वीकार नहीं हुई। कृपया नई लें"], m_device_new: ["{name} signed in on another phone", "{name} ने दूसरे फ़ोन पर साइन इन किया"],
  m_leave_new: ["{name} asks for leave, {dates}", "{name} ने छुट्टी माँगी है, {dates}"], m_leave_decided_approved: ["Your leave {dates} is approved", "आपकी छुट्टी {dates} मंज़ूर हुई"], m_leave_decided_rejected: ["Your leave {dates} was rejected", "आपकी छुट्टी {dates} नामंज़ूर हुई"], m_leave_decided_to_hr: ["Your supervisor agreed to your leave {dates}. HR decides next", "सुपरवाइज़र आपकी छुट्टी {dates} पर सहमत हैं। अब HR फ़ैसला करेगा"], m_leave_decided_cancelled: ["Your leave {dates} was taken back", "आपकी छुट्टी {dates} वापस ली गई"], m_leave_decided_kept: ["Your leave {dates} was not taken back", "आपकी छुट्टी {dates} वापस नहीं ली गई"],
  s_on_leave: ["On leave", "छुट्टी पर"], s_half_leave: ["Half day leave", "आधे दिन की छुट्टी"], f_leave_not_counted: ["This leave day was not taken from the balance", "छुट्टी का यह दिन बैलेंस से नहीं कटा"], f_turn_needed: ["Second photo missing or unclear", "दूसरी फ़ोटो नहीं है या साफ़ नहीं है"], f_not_turned: ["The head was not turned", "सिर घुमाया नहीं गया"], f_face_mismatch: ["The face looks different", "चेहरा अलग लगता है"], f_unpaid_leave: ["Unpaid", "बिना वेतन"], f_punched_on_leave: ["Worked on a leave day", "छुट्टी के दिन काम किया"],
  // More
  language: ["Language", "भाषा"], messages: ["Messages", "संदेश"], no_messages: ["No messages yet", "अभी कोई संदेश नहीं"], sign_out: ["Sign out", "साइन आउट"], sign_out_sure: ["Sign out on this phone?", "इस फ़ोन से साइन आउट करें?"], sign_out_waiting: ["{n} punches are not sent yet. They stay on this phone until you sign in here again.", "{n} पंच अभी नहीं भेजे गए। जब तक आप यहाँ फिर साइन इन नहीं करते, वे इसी फ़ोन में रहेंगे।"],
  site: ["Site", "साइट"], shift: ["Shift", "शिफ़्ट"], version: ["Version {v}", "वर्शन {v}"],
  // Status
  s_working: ["Working", "काम पर"], s_inside: ["In now", "अभी अंदर"], s_not_in: ["Not in yet", "अभी नहीं आए"], s_present: ["Present", "उपस्थित"], s_half_day: ["Half day", "आधा दिन"], s_absent: ["Absent", "अनुपस्थित"], s_holiday: ["Holiday", "छुट्टी"], s_weekly_off: ["Weekly off", "साप्ताहिक छुट्टी"], s_punch_missing: ["Punch missing", "पंच छूटा"], s_needs_review: ["Being checked", "जाँच में"],
  s_waiting: ["Being checked", "जाँच में"], s_accepted: ["Accepted", "स्वीकार"], s_rejected: ["Rejected", "नामंज़ूर"], s_pending: ["Correction asked", "सुधार माँगा"], s_approved: ["Corrected", "सुधारा गया"], s_cancelled: ["Cancelled", "रद्द"],
  f_offline: ["Made without network", "बिना नेटवर्क के"], f_face_unapproved: ["Face photo not approved yet", "चेहरे की फ़ोटो अभी मंज़ूर नहीं"], f_photo_lost: ["The selfie could not be saved", "सेल्फ़ी सेव नहीं हो सकी"], f_no_selfie: ["No selfie", "सेल्फ़ी नहीं"], f_clock_wrong: ["Phone clock is wrong", "फ़ोन की घड़ी गलत है"], f_clock_changed: ["Phone clock was changed", "फ़ोन की घड़ी बदली गई"], f_very_late: ["Sent more than 7 days later", "7 दिन से ज़्यादा बाद भेजा"], f_locked_month: ["Month was locked", "महीना लॉक था"], f_refused_before: ["Refused at first, but the phone did not get the answer", "पहले मना हुआ था, पर फ़ोन को जवाब नहीं मिला"],
} satisfies Record<string, [string, string]>;

export type Word = keyof typeof W;
type Values = Record<string, string | number>;
export const has = (k: string): k is Word => k in W;
export function say(lang: Language, key: Word, values: Values = {}): string {
  return (lang === "te" ? TE[key] : W[key][lang === "hi" ? 1 : 0]).replace(/\{(\w+)\}/g, (_, k: string) => String(values[k] ?? ""));
}

export const LanguageContext = createContext<{ lang: Language; setLang: (l: Language) => void }>({ lang: "en", setLang: () => {} });
export function useWords() {
  const { lang, setLang } = useContext(LanguageContext);
  const t = (key: Word, values?: Values) => say(lang, key, values);
  return {
    lang, setLang, t,
    /** Words for a server code: the reason first, then a flag, then the general text. */
    why: (code: string) => (has(`e_${code}`) ? t(`e_${code}` as Word) : has(`f_${code}`) ? t(`f_${code}` as Word) : t("e_unknown")),
    /** What a mark on a punch means for whoever looks at it. `why` tells the person what to do. */
    flag: (code: string) => (has(`f_${code}`) ? t(`f_${code}` as Word) : has(`e_${code}`) ? t(`e_${code}` as Word) : t("e_unknown")),
    status: (s: string) => (has(`s_${s}`) ? t(`s_${s}` as Word) : s),
    ...formats(lang),
  };
}

// India time by our own sum. Old Android phones have no time-zone data for Intl, and India has no summer time.
const SHIFT = 330 * 60_000;
const DAYS = { en: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"], hi: ["रवि", "सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि"], te: ["ఆది", "సోమ", "మంగళ", "బుధ", "గురు", "శుక్ర", "శని"] };
const MONTHS = { en: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"], hi: ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"], te: ["జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్", "జూలై", "ఆగస్టు", "సెప్టెంబర్", "అక్టోబర్", "నవంబర్", "డిసెంబర్"] };
const UNITS = { en: { h: "h", min: "m", m: "m", km: "km" }, hi: { h: " घं", min: " मि", m: "मी", km: "किमी" }, te: { h: " గం", min: " ని", m: "మీ", km: "కిమీ" } };
const two = (n: number) => String(n).padStart(2, "0");
export const india = (d: Date) => new Date(d.getTime() + SHIFT);
export const indiaDay = (d: Date = new Date()) => india(d).toISOString().slice(0, 10);
export const indiaTime = (v: string | Date | null | undefined) => (v ? india(new Date(v)).toISOString().slice(11, 16) : "–");
export const moment = (day: string, time: string, plusDays = 0) => new Date(Date.parse(`${day}T${time}:00Z`) - SHIFT + plusDays * 86400_000).toISOString();
/** A work day begins 5 hours before its shift. An earlier time on the clock, like 00:20, is already the next date. */
export function inMoment(day: string, time: string, shiftStart: string): string {
  const minutes = (v: string) => Number(v.slice(0, 2)) * 60 + Number(v.slice(3, 5));
  return moment(day, time, minutes(time) < minutes(shiftStart) - 300 ? 1 : 0);
}
export const moveMonth = (m: string, by: number) => { const [y = 2026, n = 1] = m.split("-").map(Number); return new Date(Date.UTC(y, n - 1 + by, 15)).toISOString().slice(0, 7); };
export function formats(lang: Language) {
  return {
    time: indiaTime,
    day: (v: string) => { const d = new Date(`${v}T00:00:00Z`); return `${DAYS[lang][d.getUTCDay()]}, ${d.getUTCDate()} ${MONTHS[lang][d.getUTCMonth()]}`; },
    month: (m: string) => { const [y, n = "1"] = m.split("-"); return `${MONTHS[lang][Number(n) - 1]} ${y}`; },
    hours: (m: number) => `${Math.floor(m / 60)}${UNITS[lang].h} ${two(m % 60)}${UNITS[lang].min}`,
    /** One day, or from a day to another. */
    days: (a: string, b: string) => { const one = (v: string) => { const d = new Date(`${v}T00:00:00Z`); return `${d.getUTCDate()} ${MONTHS[lang][d.getUTCMonth()]}`; }; return a === b ? one(a) : `${one(a)} – ${one(b)}`; },
    weekdays: [...DAYS[lang].slice(1), DAYS[lang][0]!],
    metres: (m: number) => (m < 1000 ? `${Math.round(m)} ${UNITS[lang].m}` : `${(m / 1000).toFixed(1)} ${UNITS[lang].km}`),
  };
}
