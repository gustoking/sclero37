"""Public page, view and link totals. Set COUNT_ORIGIN to "" to disable on rebuild."""
import re
from pathlib import Path

COUNT_ORIGIN = "https://sclero37-count.sclero37.workers.dev"
LIVE_HOST = "gustoking.github.io"

MARK_OPEN, MARK_CLOSE = "<!--count-->", "<!--/count-->"


def enabled():
    return bool(COUNT_ORIGIN)


def origin():
    return COUNT_ORIGIN


# Counts only on the live host, never for automated browsers, and never when the
# visitor's browser sends Do Not Track or Global Privacy Control.
_JS = r"""(function(){
  var EP='__ORIGIN__/count', n=navigator;
  window.sclero37Count=function(){};
  if(location.origin!=='https://__HOST__'||n.webdriver||n.doNotTrack==='1'||window.doNotTrack==='1'||n.globalPrivacyControl===true||!window.fetch) return;
  var page=location.pathname.replace(/index\.html$/,'').slice('/sclero37/'.length);
  if(!location.pathname.startsWith('/sclero37/')||!['','Explore.html','reports/SCLERO37-Clinician-Dossier.html','reports/nifedipine-vs-bosentan.html'].includes(page)) return;
  window.sclero37Count=function(kind,name){
    fetch(EP+'?kind='+kind+'&name='+encodeURIComponent(name),{
      method:'POST',credentials:'omit',referrerPolicy:'no-referrer',keepalive:true,redirect:'error'
    }).catch(function(){});
  };
  window.sclero37CountView=function(v){ window.sclero37Count('view',v); };
  var first=function(){ window.sclero37Count('page',page); };
  if(document.visibilityState==='prerender') document.addEventListener('visibilitychange',function f(){ if(document.visibilityState==='visible'){ document.removeEventListener('visibilitychange',f); first(); } });
  else first();
  document.addEventListener('click',function(e){
    var a=e.target&&e.target.closest&&e.target.closest('[data-count]');
    if(a) window.sclero37Count('click',a.getAttribute('data-count'));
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
    "<strong>How visits are counted.</strong> We use Cloudflare to count page loads, views opened "
    "and clicks on a few links such as the clinician dossier. Each count records the time and "
    "a fixed label. The counter uses no cookies or visitor IDs. It sends no search terms, "
    "referring addresses or paper details. Cloudflare processes the connection, but we do not "
    "save IP addresses in our counts. Do Not Track and Global Privacy Control turn counting off."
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
