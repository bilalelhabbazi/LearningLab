import {useLayoutEffect,useState} from 'react'

// Only interface labels are translated. Keep course material, form values and member posts intact.
const labels=`
VOTRE ESPACE|YOUR SPACE|فضاؤك
Espace d’apprentissage|Learning space|فضاء التعلم
LEARNING LAB / ESPACE PERSONNEL|LEARNING LAB / PERSONAL SPACE|LEARNING LAB / الفضاء الشخصي
SCIENCE DES DONNÉES|DATA SCIENCE|علم البيانات
Apprendre à|Learn at|تعلّم
votre rythme.|your own pace.|بوتيرتك الخاصة
Des recommandations qui évoluent avec vos lectures, vos notes et vos favoris.|Suggestions that evolve with your viewing, ratings and favorites.|توصيات تتطور مع مشاهداتك وتقييماتك ومفضلاتك.
Se connecter|Sign in|تسجيل الدخول
Se connecter →|Sign in →|دخول
Connectez-vous pour explorer les ressources et retrouver votre progression.|Sign in to browse resources and resume learning.|سجّل الدخول لاستكشاف الدروس ومتابعة تقدمك.
Adresse e-mail|Email|البريد الإلكتروني
Mot de passe|Password|كلمة المرور
Déconnexion|Sign out|تسجيل الخروج
Explorer|Explore|استكشف
Cours|Courses|الدورات
Mes favoris|Favorites|المفضلة
Mon parcours|My path|مساري
Ma bibliothèque|Library|مكتبتي
Planning|Calendar|جدول الدراسة
Défis et badges|Challenges and badges|التحديات والشارات
Notifications|Notifications|الإشعارات
Mon profil|My profile|ملفي الشخصي
Administration|Administration|الإدارة
LA CURIOSITÉ COMME POINT DE DÉPART|FOLLOW YOUR CURIOSITY|البداية بالفضول
Quel sujet voulez-vous|What would you like|ماذا ترغب
explorer aujourd’hui ?|to explore today?|في تعلمه اليوم؟
Retrouvez vos cours en français, en arabe et en anglais. Enregistrez vos favoris pour affiner les suggestions.|Browse courses in French, Arabic and English. Save favorites to improve suggestions.|تصفح دورات بالفرنسية والعربية والإنجليزية وأضف المفضلة لتخصيص الاقتراحات.
COURS DISPONIBLES|AVAILABLE COURSES|الدورات المتوفرة
Choisissez votre objectif|Choose your goal|اختر هدفك
Personnaliser mon parcours|Personalize my path|خصّص مساري
Continuer à apprendre|Continue learning|متابعة التعلم
Recherche intelligente|Smart search|بحث ذكي
Rechercher|Search|بحث
Vos centres d’intérêt|Your interests|اهتماماتك
Quelques mots pour orienter vos premières recommandations ; votre historique prend ensuite le relais.|Enter a few interests to get started. Your history will guide future recommendations.|أدخل بعض اهتماماتك لتخصيص الاقتراحات الأولى ثم نعتمد على سجل التعلم.
Enregistrer|Save|حفظ
UNE PISTE POUR CONTINUER|UP NEXT|خطوتك التالية
Recommandé pour vous|Recommended for you|مقترحات لك
Méthode|Method|الطريقة
À EXPLORER|EXPLORE|استكشف
Le catalogue|Catalog|الفهرس
Tous les cours|All courses|كل الدورات
Tous les niveaux|All levels|كل المستويات
Tous les formats|All formats|كل الصيغ
Toutes les langues|All languages|كل اللغات
Toutes les catégories|All categories|كل الفئات
Rechercher une ressource|Find a resource|ابحث عن درس
Rechercher un cours, une chaîne, un thème…|Find a course, channel or topic…|ابحث عن دورة أو قناة أو موضوع…
Précédent|Previous|السابق
Suivant|Next|التالي
PARCOURS|LEARNING PATHS|المسارات
Les cours|Courses|الدورات
Voir le cours →|View course →|عرض الدورة
Débutant|Beginner|مبتدئ
Intermédiaire|Intermediate|متوسط
Avancé|Advanced|متقدم
Français|French|الفرنسية
Vidéos|Videos|فيديوهات
Documents PDF|PDF documents|ملفات PDF
Fermer la ressource|Close lesson|إغلاق الدرس
Passages déjà consultés|Watched sections|المقاطع التي تمت مشاهدتها
Ajouter aux favoris|Add to favorites|أضف إلى المفضلة
Dans mes favoris|Saved to favorites|في المفضلة
Votre note :|Your rating|تقييمك
Pas intéressé|Not interested|غير مهتم
Réafficher|Show again|عرض مجددا
Regarder plus tard|Watch later|المشاهدة لاحقاً
Retirer de ma liste|Remove from list|إزالة من قائمتي
Signaler|Report|إبلاغ
Quiz|Quiz|اختبار
Notes|Notes|ملاحظات
Assistant|Tutor|المساعد
Discussion|Discussion|النقاش
Similaires|Similar|مشابهة
Noter à cet instant|Save note at this time|حفظ ملاحظة في هذه اللحظة
Ma note privée…|My private note…|ملاحظتي الخاصة…
Assistant du cours|Course assistant|مساعد الدورة
Posez une question…|Ask a question…|اطرح سؤالاً…
Envoyer|Send|إرسال
Publier|Publish|نشر
Répondre|Reply|رد
Discussion et questions|Discussion and questions|نقاش وأسئلة
Actualiser|Refresh|تحديث
Valider mes réponses|Check answers|تحقق من إجاباتي
Test de positionnement|Placement test|اختبار تحديد المستوى
Mon objectif|My goal|هدفي
Mon niveau|My level|مستواي
Nom affiché sur le certificat et le classement|Name on certificate and leaderboard|الاسم في الشهادة والترتيب
Centres d’intérêt|Interests|الاهتمامات
Objectif quotidien en minutes|Daily goal in minutes|الهدف اليومي بالدقائق
Afficher mon nom et mes XP dans le classement public|Show my name and XP on the public leaderboard|عرض اسمي ونقاطي في الترتيب العام
Créer mon parcours|Create my path|إنشاء مساري
Modifier mon profil|Edit profile|تعديل الملف
Minutes aujourd’hui|Minutes today|دقائق اليوم
Niveau|Level|المستوى
Jours consécutifs|Day streak|أيام متتالية
Points XP|XP points|نقاط الخبرة
À revoir en priorité|Review first|للمراجعة أولا
Explorer les cours|Browse courses|تصفح الدورات
Apprécié par des profils similaires|Liked by similar learners|أعجب متعلمين مشابهين
Mes cours|My courses|دوراتي
Historique|History|سجل المشاهدة
À regarder|Watch later|للمشاهدة
Mes notes|My notes|ملاحظاتي
Masqués|Hidden|المخفية
Retirer|Remove|إزالة
Planifier|Schedule|جدولة
Sans cours associé|No linked course|بدون دورة
Sujet à réviser|Topic to review|موضوع للمراجعة
Rang|Level|الرتبة
Défi de la semaine|Weekly challenge|تحدي الأسبوع
Défi hebdomadaire|Weekly challenge|التحدي الأسبوعي
Mes badges|My badges|شاراتي
Classement volontaire|Opt-in leaderboard|الترتيب الاختياري
Tout marquer comme lu|Mark all as read|تعليم الكل كمقروء
M’inscrire au cours|Enroll|التسجيل في الدورة
Me désinscrire|Unenroll|إلغاء التسجيل
Continuer|Continue|متابعة
Partager|Share|مشاركة
Lien copié|Link copied|تم نسخ الرابط
Certificat PDF|PDF certificate|شهادة PDF
Forum du cours|Course forum|منتدى الدورة
Tableau de bord|Dashboard|لوحة التحكم
Atelier pédagogique|Teaching tools|أدوات التدريس
Contenus et comptes|Content and accounts|المحتوى والحسابات
Interactions|Interactions|التفاعلات
Algorithmes|Algorithms|الخوارزميات
Évaluation|Evaluation|التقييم
Suivi|Monitoring|المتابعة
Matrices|Matrices|المصفوفات
Recommandations|Recommendations|التوصيات
Catégories|Categories|الفئات
Modération|Moderation|الإشراف
Synchronisation|Sync|المزامنة
Exports|Exports|التصدير
Cours les mieux notés|Top-rated courses|الدورات الأعلى تقييماً
Cours disponibles|Available courses|الدورات المتوفرة
Affecter un cours|Assign a course|تعيين دورة
Affecter|Assign|تعيين
Catégories et sous-catégories|Categories and subcategories|الفئات والفئات الفرعية
Modifier le quiz publié|Edit published quiz|تعديل الاختبار المنشور
+ Question|+ Question|إضافة سؤال
Hybride en production|Live hybrid weights|أوزان النظام الهجين
Avec historique|With history|مع السجل
Sans historique|Without history|بدون سجل
Appliquer|Apply|تطبيق
Choisir un cours|Select a course|اختر دورة
Comparer pour un compte|Compare for an account|مقارنة لحساب
Actualisation YouTube|YouTube updates|تحديثات يوتيوب
Détecter les vidéos indisponibles|Check video availability|فحص توفر الفيديوهات
Discussion et questions|Discussion and questions|النقاش والأسئلة
Tous les niveaux|All levels|كل المستويات
Tous niveaux|All levels|كل المستويات
Planifier|Schedule|جدولة
Une piste pour continuer|Continue learning|مواصلة التعلم
Notez quelques vidéos pour découvrir les suggestions de profils proches.|Rate a few videos to see suggestions from similar learners.|قيّم بعض الفيديوهات للحصول على اقتراحات من متعلمين مشابهين.
Étudiez une minute ou passez un quiz sur quatre jours distincts cette semaine.|Study for a minute or take a quiz on four different days this week.|ادرس دقيقة أو أجب عن اختبار في أربعة أيام مختلفة هذا الأسبوع.
Participation depuis Mon profil.|Opt in under My profile.|يمكنك المشاركة من ملفك الشخصي.
Attestation après 90 % de chaque vidéo et au moins 70 % à chaque quiz. Ouvrez les PDF pour valider leur lecture.|Watch 90% of each video, open the PDFs and score at least 70% on each quiz to earn a certificate.|شاهد 90٪ من كل فيديو وافتح ملفات PDF واحصل على 70٪ على الأقل في كل اختبار لنيل الشهادة.
Aucune note.|No notes.|ليست لديك ملاحظات.
Quiz validé|Passed|ناجح
Révision recommandée|Review recommended|ينصح بالمراجعة
Poser une question ou partager une idée…|Ask a question or share an idea…|اطرح سؤالاً أو شارك فكرة…
Réponses extraites des supports disponibles. Aucune transcription YouTube automatique.|Answers come from available materials. YouTube transcripts are not retrieved automatically.|الإجابات مأخوذة من المواد المتاحة ولا يتم جلب نصوص يوتيوب تلقائياً.
Suivi des comptes|Account activity|متابعة الحسابات
Exporter les interactions|Export interactions|تصدير التفاعلات
Choisir un cours|Choose a course|اختر دورة
Choisir la leçon|Choose lesson|اختر الدرس
Profils similaires|Similar learners|ملفات متشابهة
Vidéos similaires|Similar videos|مقاطع مشابهة
Aucune ressource pour le moment.|No resources yet.|لا توجد دروس حاليا.
`.trim().split('\n').map(s=>s.split('|'))
const catalog=new Map(labels.map(x=>[x[0],x]))
const originals=new WeakMap<Node,{source:string,last:string}>()

export function Preferences(){
 const [lang,set]=useState(localStorage.getItem('lab-language')||'fr')
 const [dark,toggle]=useState(localStorage.getItem('lab-mode')==='dark')
 useLayoutEffect(()=>{
  const root=document.documentElement
  root.dataset.mode=dark?'dark':'light'
  localStorage.setItem('lab-mode',root.dataset.mode)
 },[dark])
 useLayoutEffect(()=>{
  document.documentElement.lang=lang
  document.documentElement.dir=lang==='ar'?'rtl':'ltr'
  localStorage.setItem('lab-language',lang)
  const index=['fr','en','ar'].indexOf(lang)
  function translate(node:Node){
   if(node.nodeType!==3||!node.parentElement||node.parentElement.closest('textarea,script,style,.preferences,blockquote,.quiz fieldset,.tint'))return
   const text=node.nodeValue||''
   const prior=originals.get(node)
   const source=prior?.last===text?prior.source:text
   const key=source.trim().replace(/^[◉↗◎◷♢▤▦❒★☆⚙←]+\s*/,'').replace(/\s+→$/,'').trim()
   const row=catalog.get(key.replace(/\s+/g,' '))
   if(!row)return
   const next=source.replace(key,row[index])
   if(node.parentElement instanceof HTMLOptionElement&&!node.parentElement.hasAttribute('value'))node.parentElement.value=source
   originals.set(node,{source,last:next})
   if(next!==text)node.nodeValue=next
  }
  function visit(node:Node){
    if(node.nodeType===3){translate(node);return}
    const walker=document.createTreeWalker(node,NodeFilter.SHOW_TEXT)
    let n:Node|null
    while((n=walker.nextNode()))translate(n)
    if(node instanceof Element){
     for(const el of [node,...node.querySelectorAll('[placeholder]')]){
       const key=el.getAttribute('data-hint')||el.getAttribute('placeholder')
       if(key&&catalog.has(key)){el.setAttribute('data-hint',key);el.setAttribute('placeholder',catalog.get(key)![index])}
     }
    }
  }
  visit(document.body)
  const observer=new MutationObserver(changes=>{for(const c of changes){if(c.type==='characterData')translate(c.target);else c.addedNodes.forEach(visit)}})
  observer.observe(document.body,{subtree:true,childList:true,characterData:true})
  return ()=>observer.disconnect()
 },[lang])
 return <div className="preferences"><select aria-label="Langue de l’interface" value={lang} onChange={e=>set(e.target.value)}><option value="fr">Français</option><option value="ar">العربية</option><option value="en">English</option></select><button aria-label="Mode sombre" aria-pressed={dark} onClick={()=>toggle(!dark)}>{dark?'☀':'☾'}</button></div>
}

