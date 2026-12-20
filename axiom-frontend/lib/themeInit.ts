// Отдельный файл без "use client": app/layout.tsx (серверный) вставляет эту строку в <head>.
// Скрипт ставит тему до отрисовки, чтобы не было вспышки не той темы, и следит за сменой темы в системе.
// data-theme-pref — выбор ученика (system | light | dark), data-theme — что показываем (light | dark).
export const THEME_INIT = `(function(){var d=document.documentElement,p='system';
try{var t=localStorage.getItem('axiom-theme');if(t==='light'||t==='dark')p=t}catch(e){}
var m=window.matchMedia&&window.matchMedia('(prefers-color-scheme: light)');
function apply(){var q=d.dataset.themePref;d.dataset.theme=q==='system'?(m&&m.matches?'light':'dark'):q;window.dispatchEvent(new Event('axiom-theme'))}
d.dataset.themePref=p;apply();
if(m){if(m.addEventListener)m.addEventListener('change',apply);else if(m.addListener)m.addListener(apply)}})()`;
