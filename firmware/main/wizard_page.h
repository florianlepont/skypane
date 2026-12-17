/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The fixed parts the first-setup pages add to the setup page's look
 * (setup_page.h): the step bar, the Bienvenue drawing with the plane
 * crossing it, the round result marks, the panel thumbnail, the link
 * button, and the small script of the waiting page. Movement stops under
 * prefers-reduced-motion. No external resource: the phone has no Internet
 * while it is joined to the frame. Included by wizard_portal.c only. */
#pragma once

#define FP_WIZARD_PAGE_CSS \
    ".brand{margin-bottom:18px}" \
    "h1{font-size:34px}" \
    ".steps{display:flex;gap:6px;margin:0 0 8px}" \
    ".steps span{flex:1;height:4px;border-radius:2px;" \
    "background:color-mix(in srgb,var(--text) 20%,transparent)}" \
    ".steps .on{background:var(--accent)}" \
    ".nav{display:flex;align-items:center;justify-content:space-between;margin:0 0 20px;" \
    "min-height:44px}" \
    ".nav .back{margin:0}" \
    ".stepno{margin:0 0 0 auto;font-size:13px;" \
    "color:color-mix(in srgb,var(--text) 70%,transparent)}" \
    ".hero{display:flex;flex-direction:column;align-items:center;text-align:center;" \
    "gap:22px;padding-top:12px}" \
    ".hero h1,.hero .hint{margin:0}" \
    ".hero .hint{margin-top:-14px}" \
    ".mini{width:210px;height:270px;border-radius:14px;background:#1F2430;padding:14px;" \
    "box-shadow:0 18px 40px rgba(31,36,48,.22)}" \
    ".thumb{width:210px;height:280px;border-radius:14px;background:#1F2430;padding:12px;" \
    "box-shadow:0 18px 40px rgba(31,36,48,.22)}" \
    ".thumb img{width:100%;height:100%;border-radius:4px;display:block}" \
    ".hero .scan{margin:0;font-size:17px;opacity:.75}" \
    ".waitrow{display:flex;align-items:center;gap:12px;font-size:19px;margin:4px 0 -4px}" \
    ".hero+a.btn{margin-top:28px}" \
    "@media(max-height:760px){.hero{gap:14px;padding-top:0}.hero .hint{margin-top:-8px}" \
    ".ring{width:72px;height:72px}.thumb{width:150px;height:200px;padding:9px}" \
    ".hero+a.btn{margin-top:20px}}" \
    ".scr{position:relative;height:100%;border-radius:4px;background:#fff;overflow:hidden;" \
    "color:#1F2430;text-align:left}" \
    ".scr .k{position:absolute;left:12px;top:12px;font-size:9px;font-weight:700;" \
    "letter-spacing:.08em;color:#5B6472}" \
    ".scr .city{position:absolute;left:12px;top:30px;font-size:44px;font-weight:900;" \
    "line-height:.9;letter-spacing:-.04em}" \
    ".scr .fl{position:absolute;right:12px;bottom:12px;font-size:13px;font-weight:700}" \
    ".fly{position:absolute;left:190px;top:74px;width:330px;height:auto;" \
    "animation:fly 9s linear infinite}" \
    "@keyframes fly{to{transform:translateX(-560px)}}" \
    ".ring{display:grid;place-items:center;width:92px;height:92px;border-radius:50%}" \
    ".ring.wait{background:var(--card);border:1px solid var(--line);" \
    "box-shadow:0 16px 40px rgba(31,36,48,.12)}" \
    ".ring.ok{background:#2E9E5B;box-shadow:0 16px 40px rgba(46,158,91,.35)}" \
    ".ring.no{background:#B42318;box-shadow:0 16px 40px rgba(180,35,24,.35)}" \
    ".ring.ok,.ring.no{animation:okc .7s ease-out both}" \
    ".ring path.p{stroke-dasharray:60;animation:okp 1.2s ease-out both}" \
    "@keyframes okp{0%,10%{stroke-dashoffset:60}60%,100%{stroke-dashoffset:0}}" \
    "@keyframes okc{0%{transform:scale(.6);opacity:0}50%{transform:scale(1.08);opacity:1}" \
    "100%{transform:scale(1)}}" \
    ".spin{animation:spin 1s linear infinite}" \
    "@keyframes spin{to{transform:rotate(360deg)}}" \
    ".card{display:flex;flex-direction:column;gap:12px;padding:16px;margin:0 0 24px;" \
    "background:var(--card);border-radius:22px;" \
    "box-shadow:0 1px 2px rgba(23,25,31,.06),0 8px 24px rgba(23,25,31,.06)}" \
    ".card button{margin-top:10px}" \
    "a.btn{display:flex;align-items:center;justify-content:center;width:100%;height:50px;" \
    "border-radius:14px;background:var(--accent);color:var(--on);font-size:17px;" \
    "font-weight:600;text-decoration:none}" \
    ".lock{width:14px;height:14px;flex:none;opacity:.7}" \
    ".vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}" \
    "@media(prefers-reduced-motion:reduce){.fly{animation:none;left:-70px}" \
    ".ring.ok,.ring.no,.ring path.p,.spin{animation:none}}"

/* The Wi-Fi mark of a row: the outer arc, the inner arc and the dot; an
 * arc the signal does not reach is drawn faint. */
#define FP_WIZARD_SIGNAL_OPEN \
    "<svg viewBox=\"0 0 20 20\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.8\" " \
    "stroke-linecap=\"round\" aria-hidden=\"true\">"
#define FP_WIZARD_SIGNAL_DOT \
    "<circle cx=\"10\" cy=\"14\" r=\"1.4\" fill=\"currentColor\" stroke=\"none\"/></svg>"

#define FP_WIZARD_ICON_LOCK \
    "<svg class=\"lock\" viewBox=\"0 0 16 16\" fill=\"none\" stroke=\"currentColor\" " \
    "stroke-width=\"1.6\" aria-hidden=\"true\"><rect x=\"3.5\" y=\"7\" width=\"9\" " \
    "height=\"7\" rx=\"1.5\"/><path d=\"M5.5 7V5a2.5 2.5 0 0 1 5 0v2\"/></svg>"

/* The small spinner beside "Please wait" on the connected page. */
#define FP_WIZARD_SPINNER \
    "<svg class=\"spin\" width=\"26\" height=\"26\" viewBox=\"0 0 50 50\" fill=\"none\" " \
    "stroke-width=\"6\" stroke-linecap=\"round\" aria-hidden=\"true\"><circle cx=\"25\" " \
    "cy=\"25\" r=\"19\" style=\"stroke:var(--field)\"/><path d=\"M25 6A19 19 0 0 1 44 25\" " \
    "stroke=\"currentColor\"/></svg>"

#define FP_WIZARD_MARK_WAIT \
    "<div class=\"ring wait\" aria-hidden=\"true\"><svg class=\"spin\" width=\"46\" " \
    "height=\"46\" viewBox=\"0 0 50 50\" fill=\"none\" stroke-width=\"6\" " \
    "stroke-linecap=\"round\"><circle cx=\"25\" cy=\"25\" r=\"19\" style=\"stroke:var(--field)\"/>" \
    "<path d=\"M25 6A19 19 0 0 1 44 25\" stroke=\"currentColor\"/></svg></div>"
#define FP_WIZARD_MARK_OK \
    "<div class=\"ring ok\" aria-hidden=\"true\"><svg width=\"44\" height=\"44\" " \
    "viewBox=\"0 0 64 64\" fill=\"none\" stroke=\"#fff\" stroke-width=\"8\" " \
    "stroke-linecap=\"round\" stroke-linejoin=\"round\"><path class=\"p\" " \
    "d=\"M14 33L27 46L50 20\"/></svg></div>"
#define FP_WIZARD_MARK_NO \
    "<div class=\"ring no\" aria-hidden=\"true\"><svg width=\"40\" height=\"40\" " \
    "viewBox=\"0 0 64 64\" fill=\"none\" stroke=\"#fff\" stroke-width=\"8\" " \
    "stroke-linecap=\"round\"><path class=\"p\" d=\"M18 18L46 46M46 18L18 46\"/></svg></div>"

/* While the frame tries the network: asks /status every second and, once
 * the answer is final, reloads the page, which the frame then serves as
 * the result. The phone can drop off the frame's network for a moment
 * while the frame changes channel, so a failed request is simply asked
 * again. */
#define FP_WIZARD_JOIN_JS \
    "(function(){function p(){fetch('/status',{cache:'no-store'})" \
    ".then(function(r){return r.json()}).then(function(j){" \
    "if(j.state==='trying'){setTimeout(p,1000)}else{location.replace(location.href)}}," \
    "function(){setTimeout(p,1000)})}setTimeout(p,1000)})();"

/* Le cadre est connecté goes to /fin by itself after a few seconds, as OK
 * does: the frame then stops its access point and iOS closes the captive
 * window with it. A plain refresh, so it works without scripts too. */
#define FP_WIZARD_JOINED_CLOSE \
    "<meta http-equiv=\"refresh\" content=\"10;url=/fin\">"

/* Without scripts the waiting page reloads itself instead. */
#define FP_WIZARD_JOIN_NOSCRIPT \
    "<noscript><meta http-equiv=\"refresh\" content=\"3\"></noscript>"
