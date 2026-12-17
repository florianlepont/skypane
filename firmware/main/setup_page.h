/* SPDX-FileCopyrightText: 2026 Florian Lepont
 * SPDX-License-Identifier: Apache-2.0 */
/* The fixed parts of the setup page: the stylesheet and the icons, in the
 * companion's look (its sky background, white grouped rows with dark icon
 * chips, large title, black primary button; Light and Dark follow the
 * phone), cut down to what the three steps use. No external resource: the
 * phone has no Internet while it is joined to the frame. Included by
 * setup_portal.c only. */
#pragma once

#define FP_SETUP_PAGE_CSS \
    ":root{--bg1:#E7EEF7;--bg2:#F1F3F6;--bg3:#EDF1F6;--card:#fff;--text:#17191F;" \
    "--line:#DAE1EB;--field:#E9EEF5;--accent:#1F2430;--on:#fff;--ok:#16A34A;--err:#BE123C}" \
    "@media(prefers-color-scheme:dark){:root{--bg1:#12151D;--bg2:#161A24;--bg3:#1A1F2B;" \
    "--card:#1C222D;--text:#F1F3F6;--line:#2A3040;--field:#161A24;--accent:#F2EFE9;" \
    "--on:#14171F;--ok:#4ADE80;--err:#FB7185}}" \
    "*{box-sizing:border-box}" \
    ":root{color-scheme:light dark}" \
    "html{background:linear-gradient(var(--bg1),var(--bg2) 45%,var(--bg3)) var(--bg3);" \
    "min-height:100%}" \
    "body{margin:0;color:var(--text);font:16px/1.4 -apple-system,BlinkMacSystemFont," \
    "\"Segoe UI\",Roboto,sans-serif}" \
    "main{max-width:560px;margin:0 auto;padding:16px 20px 48px}" \
    ".brand{display:flex;align-items:center;gap:8px;font-size:22px;font-weight:700;" \
    "letter-spacing:-.02em;margin:4px 0 40px}" \
    ".brand svg{width:30px;height:30px}" \
    ".back{display:inline-flex;align-items:center;gap:6px;color:var(--text);" \
    "font-weight:600;text-decoration:none;min-height:44px;margin:0 0 8px}" \
    "h1{font-size:32px;font-weight:700;letter-spacing:-.03em;line-height:1.1;" \
    "margin:0 0 6px;overflow-wrap:anywhere}" \
    ".hint{color:color-mix(in srgb,var(--text) 70%,transparent);font-size:15px;margin:0 0 32px}" \
    "h2{font-size:13px;font-weight:600;color:color-mix(in srgb,var(--text) 70%,transparent);" \
    "margin:0 0 8px 16px}" \
    "ul{list-style:none;margin:0 0 24px;padding:0;background:var(--card);border-radius:22px;" \
    "box-shadow:0 1px 2px rgba(23,25,31,.06),0 8px 24px rgba(23,25,31,.06);overflow:hidden}" \
    "li+li{border-top:1px solid var(--line)}" \
    "li>a,li>div{display:flex;align-items:center;gap:12px;min-height:56px;padding:10px 16px;" \
    "color:inherit;text-decoration:none}" \
    ".chip{display:grid;place-items:center;flex:none;width:32px;height:32px;" \
    "border-radius:10px;background:var(--accent);color:var(--on)}" \
    ".chip.ok{background:var(--ok);color:#fff}" \
    ".chip svg{width:18px;height:18px}" \
    ".txt{flex:1;min-width:0}" \
    ".lbl{display:block;font-size:17px;overflow-wrap:anywhere}" \
    ".det{display:block;font-size:15px;color:color-mix(in srgb,var(--text) 70%,transparent)}" \
    ".go{width:16px;height:16px;flex:none}" \
    "label{display:block;font-size:17px;margin:0 0 8px}" \
    "input[type=text],input[type=password]{width:100%;height:48px;font:inherit;font-size:17px;" \
    "color:var(--text);background:var(--field);border:1px solid var(--line);" \
    "border-radius:14px;padding:0 14px}" \
    ".field{display:block;padding:14px 16px}" \
    ".sw{appearance:none;width:52px;height:32px;border-radius:16px;margin:0;" \
    "background:color-mix(in srgb,var(--text) 45%,transparent);position:relative;flex:none}" \
    ".sw:checked{background:var(--accent)}" \
    ".sw::after{content:\"\";position:absolute;top:3px;left:3px;width:26px;height:26px;" \
    "border-radius:50%;background:#fff;transition:left .18s}" \
    ".sw:checked::after{left:23px}" \
    "button{width:100%;height:50px;border:0;border-radius:14px;background:var(--accent);" \
    "color:var(--on);font:inherit;font-size:17px;font-weight:600}" \
    ".err{color:var(--err);font-size:15px;margin:0 0 16px}" \
    "[hidden]{display:none!important}"

/* Icon paths from the companion's sprite (companion/ui/base.py). */
#define FP_SETUP_ICON_LOGO \
    "<svg viewBox=\"0 0 32 32\" aria-hidden=\"true\"><g fill=\"none\" stroke=\"currentColor\" " \
    "stroke-width=\"2.2\" stroke-linecap=\"round\" stroke-linejoin=\"round\">" \
    "<path d=\"M17 2H10A4 4 0 0 0 6 6V26A4 4 0 0 0 10 30H22A4 4 0 0 0 26 26V15\"/>" \
    "<path d=\"M20.6 14.2C20.6 12.2 18.7 11 16 11C13.2 11 11.4 12.3 11.4 14.4C11.4 16.6 " \
    "13.6 17.4 16 18.2C18.8 19.1 20.8 20 20.8 22.3C20.8 24.4 18.8 25.6 16 25.6C13.3 25.6 " \
    "11.4 24.6 11.1 22.4\"/><path d=\"M20.8 9.2L28.2 1.8\"/></g></svg>"

#define FP_SETUP_SVG_OPEN \
    "<svg viewBox=\"0 0 20 20\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"1.6\" " \
    "stroke-linecap=\"round\" stroke-linejoin=\"round\" aria-hidden=\"true\""

#define FP_SETUP_ICON_RADIO \
    FP_SETUP_SVG_OPEN "><circle cx=\"10\" cy=\"10\" r=\"1.7\"/><path d=\"M6.5 6.5a5 5 0 0 0 0 " \
    "7M13.5 6.5a5 5 0 0 1 0 7M4.1 4.1a8.3 8.3 0 0 0 0 11.8M15.9 4.1a8.3 8.3 0 0 1 0 " \
    "11.8\"/></svg>"
#define FP_SETUP_ICON_PLUS FP_SETUP_SVG_OPEN "><path d=\"M10 4v12M4 10h12\"/></svg>"
#define FP_SETUP_ICON_NEXT \
    FP_SETUP_SVG_OPEN " class=\"go\"><path d=\"M8 5l5 5-5 5\"/></svg>"
#define FP_SETUP_ICON_BACK \
    FP_SETUP_SVG_OPEN " class=\"go\"><path d=\"M12 5l-5 5 5 5\"/></svg>"
#define FP_SETUP_ICON_CHECK FP_SETUP_SVG_OPEN "><path d=\"M4 10.5l4 4 8-9\"/></svg>"
#define FP_SETUP_ICON_INFO \
    FP_SETUP_SVG_OPEN "><circle cx=\"10\" cy=\"10\" r=\"7.5\"/><path d=\"M10 9v4.5M10 " \
    "6.4v.01\"/></svg>"

/* Shows the "show password" switch and makes it work; without scripts the
 * switch stays hidden and the field works as it is. */
#define FP_SETUP_PAGE_JS \
    "var s=document.getElementById('sw'),p=document.getElementById('pw');" \
    "if(s&&p){s.parentNode.parentNode.hidden=false;" \
    "s.onchange=function(){p.type=s.checked?'text':'password'}}"
