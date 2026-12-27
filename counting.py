"""Visit counting for the public pages: one switch, one snippet, one notice.

GOATCOUNTER_CODE empty means counting is off: no snippet in any page, no
outside request, no notice. Set it to the site code of a GoatCounter account
(https://<code>.goatcounter.com) to switch counting on in the next build.

The page runs our own few lines, not GoatCounter's script, so no third-party
code executes on the site. What is sent: the page or view name, the host name
of the referring site, and whether it was a click on one of a few named links.
Nothing is stored in the browser.
"""
import re
from pathlib import Path

GOATCOUNTER_CODE = ""
LIVE_HOST = "gustoking.github.io"

MARK_OPEN, MARK_CLOSE = "<!--count-->", "<!--/count-->"


def enabled():
    return bool(GOATCOUNTER_CODE)


def origin():
    return f"https://{GOATCOUNTER_CODE}.goatcounter.com" if enabled() else ""


# Counts only on the live host, never for automated browsers, and never when the
# visitor's browser sends Do Not Track or Global Privacy Control.
_JS = r"""(function(){
  var EP='__ORIGIN__/count', n=navigator;
  window.sclero37Count=function(){};
  if(location.hostname!=='__HOST__'||n.webdriver||n.doNotTrack==='1'||window.doNotTrack==='1'||n.globalPrivacyControl===true||!n.sendBeacon) return;
  var ref='';
  try{ if(document.referrer){ var u=new URL(document.referrer); if(u.hostname!==location.hostname) ref=u.hostname; } }catch(e){}
  window.sclero37Count=function(path,isEvent){
    n.sendBeacon(EP+'?p='+encodeURIComponent(path)+(isEvent?'&e=true':'')+(ref?'&r='+encodeURIComponent(ref):'')+'&rnd='+Math.random().toString(36).slice(2,7));
  };
  var base=location.pathname.replace(/index\.html$/,'');
  window.sclero37CountView=function(v){ window.sclero37Count(base+'view/'+v); };
  var first=function(){ window.sclero37Count(base); };
  if(document.visibilityState==='prerender') document.addEventListener('visibilitychange',function f(){ if(document.visibilityState==='visible'){ document.removeEventListener('visibilitychange',f); first(); } });
  else first();
  document.addEventListener('click',function(e){
    var a=e.target&&e.target.closest&&e.target.closest('[data-count]');
    if(a) window.sclero37Count('click: '+a.getAttribute('data-count'),true);
  });
})();"""


def script():
    """The counter code alone, or '' when counting is off."""
    return _JS.replace("__ORIGIN__", origin()).replace("__HOST__", LIVE_HOST) if enabled() else ""


def snippet():
    """A <script> element for a page, or '' when counting is off."""
    return f"<script>{script()}</script>" if enabled() else ""


NOTICE_SHORT = "Visits are counted without cookies."

NOTICE_HTML = (
    "<strong>How visits are counted.</strong> This site counts how many times each page and view is "
    "opened, which site a visit came from, and clicks on a few links such as the clinician questions. "
    "It uses no cookies and stores nothing on your device. The count goes to "
    '<a href="https://www.goatcounter.com/help/gdpr" target="_blank" rel="noopener">GoatCounter</a>, '
    "a small open-source service run from Ireland, which keeps totals and not a record of you: it says "
    "it never saves your IP address. The code that sends the count is in this page and can be read. "
    "If your browser sends Do Not Track or Global Privacy Control, nothing is counted."
)


def footer_note(home):
    """One line for the footer of a page other than the workbench. `home` is the link back to it."""
    if not enabled():
        return ""
    return ('<p class="count-note" style="max-width:70rem;margin:1.5rem auto;padding:0 1rem;font-size:.86rem;'
            f'color:inherit;opacity:.9">{NOTICE_SHORT} <a href="{home}" style="color:inherit">Details on the Checks &amp; Sign-off view</a>.</p>')


def apply_to_static(path, home):
    """Refresh the counter block in a hand-written page, between the two markers before </body>."""
    p = Path(path)
    page = p.read_text()
    block = MARK_OPEN + footer_note(home) + snippet() + MARK_CLOSE
    if MARK_OPEN in page:
        new = re.sub(re.escape(MARK_OPEN) + r".*?" + re.escape(MARK_CLOSE), lambda _: block, page, flags=re.S)
    else:
        new = page.replace("</body>", block + "\n</body>", 1)
    if new != page:
        p.write_text(new)
    return new != page
