// Drag as bookmark URL (change host/case_id as needed):
// javascript:(()=>{fetch('http://127.0.0.1:8000/api/clip',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({case_id:1,url:location.href,title:document.title,html:document.documentElement.outerHTML.slice(0,200000),text:document.body.innerText.slice(0,100000),commit:true})}).then(r=>r.json()).then(d=>alert('Clipped: '+d.iocs.length+' IOCs')).catch(e=>alert('Clip error: '+e))})();
(() => {
  const endpoint = "http://127.0.0.1:8000/api/clip";
  const payload = {
    case_id: 1,
    url: location.href,
    title: document.title,
    html: document.documentElement.outerHTML.slice(0, 200000),
    text: (document.body?.innerText || "").slice(0, 100000),
    commit: true,
  };
  fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  })
    .then((r) => r.json())
    .then((d) => alert(`Clipped: ${d.iocs.length} IOCs (${d.sha256.slice(0, 8)})`))
    .catch((e) => alert(`Clip error: ${e}`));
})();
