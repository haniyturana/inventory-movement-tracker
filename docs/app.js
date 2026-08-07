const STORAGE_KEY = "inventra-static-demo-v1";
const SESSION_KEY = "inventra-demo-session";
const DEMO_ACCOUNTS = {
  "USER001": {password:"DemoUser@123", name:"Demo User", role:"user", initials:"DU"},
  "ADMIN001": {password:"DemoAdmin@123", name:"Demo Administrator", role:"admin", initials:"DA"}
};
const LOCATIONS = ["WH-A", "WH-B", "PACKING", "RETURNS", "PRODUCTION"];
const PRODUCTS = [
  ["SKU-0001","Safety Helmet","Safety",42.50,40],["SKU-0002","Nitrile Gloves","Safety",18.90,60],
  ["SKU-0003","Safety Goggles","Safety",25.00,35],["SKU-0004","Hi-Vis Vest","Safety",31.80,30],
  ["SKU-0005","Carton Box L","Packaging",4.20,100],["SKU-0006","Bubble Wrap Roll","Packaging",22.40,45],
  ["SKU-0007","Packing Tape","Packaging",6.80,80],["SKU-0008","Stretch Film","Packaging",28.60,40],
  ["SKU-0009","Cordless Drill","Tools",289.00,8],["SKU-0010","Screwdriver Set","Tools",74.50,12],
  ["SKU-0011","Adjustable Wrench","Tools",39.90,15],["SKU-0012","Utility Knife","Tools",12.40,25],
  ["SKU-0013","Extension Cable","Electrical",68.00,18],["SKU-0014","LED Work Light","Electrical",84.90,15],
  ["SKU-0015","Cable Tie Pack","Electrical",9.80,50],["SKU-0016","Circuit Breaker","Electrical",45.00,20],
  ["SKU-0017","Lubricant Spray","Maintenance",19.50,25],["SKU-0018","Cleaning Cloth","Maintenance",8.20,70],
  ["SKU-0019","Industrial Cleaner","Maintenance",33.60,20],["SKU-0020","Grease Cartridge","Maintenance",24.80,30]
];

function seededState() {
  const inventory = [];
  PRODUCTS.forEach((p, i) => LOCATIONS.forEach((location, j) => {
    const quantity = 18 + ((i * 47 + j * 29 + 31) % 185);
    inventory.push({sku:p[0], item:p[1], category:p[2], cost:p[3], minimum:p[4], location, quantity});
  }));
  const types = ["TAKE","ADD","TAKE","RETURN","TRANSFER"];
  const movements = Array.from({length:28}, (_,i) => {
    const product = PRODUCTS[(i * 7 + 3) % PRODUCTS.length];
    return {id:`MOV-DEMO-${String(28-i).padStart(4,"0")}`, type:types[i%types.length], sku:product[0], item:product[1],
      quantity:2+((i*11)%22), location:LOCATIONS[(i*3)%LOCATIONS.length],
      performedByUserId:"USER001", approvedByUserId:null,
      time:new Date(Date.now()-i*7.2e7).toISOString(), simulated:false};
  });
  return {inventory, movements, requests:[]};
}
let state;
let session = null;
try { state = JSON.parse(localStorage.getItem(STORAGE_KEY)) || seededState(); } catch { state = seededState(); }
const save = () => localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
function migrateAuditIdentifiers() {
  let changed=false;
  state.movements.forEach(movement=>{
    if(!Object.hasOwn(movement,"performedByUserId")){
      movement.performedByUserId="USER001"; changed=true;
    }
    if(!Object.hasOwn(movement,"approvedByUserId")){
      movement.approvedByUserId=movement.type==="ADJUSTMENT"?"ADMIN001":null; changed=true;
    }
  });
  state.requests.forEach(request=>{
    if(!request.requestedByUserId){request.requestedByUserId="USER001";changed=true;}
    if(request.reviewedBy&&!request.reviewedByUserId){request.reviewedByUserId="ADMIN001";changed=true;}
  });
  if(changed)save();
}
migrateAuditIdentifiers();
const money = n => new Intl.NumberFormat("en-MY",{style:"currency",currency:"MYR"}).format(n);
const esc = s => String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const $ = id => document.getElementById(id);

function showToast(message, error=false) {
  const toast=$("toast"); toast.textContent=message; toast.className=`toast show${error?" error":""}`;
  clearTimeout(showToast.timer); showToast.timer=setTimeout(()=>toast.className="toast",2800);
}
function totalBySku() {
  return PRODUCTS.map(p => {
    const rows=state.inventory.filter(x=>x.sku===p[0]); const quantity=rows.reduce((s,x)=>s+x.quantity,0);
    return {sku:p[0],item:p[1],quantity,value:quantity*p[3],minimum:p[4]};
  });
}
function renderDashboard() {
  const skuTotals=totalBySku();
  $("inventoryValue").textContent=money(skuTotals.reduce((s,x)=>s+x.value,0));
  $("totalItems").textContent=skuTotals.length;
  $("lowStock").textContent=skuTotals.filter(x=>x.quantity<=x.minimum).length;
  $("todayMovements").textContent=state.movements.filter(x=>Date.now()-new Date(x.time)<864e5).length;
  const days=Array.from({length:14},(_,i)=>({label:new Date(Date.now()-(13-i)*864e5).toLocaleDateString("en-MY",{day:"2-digit",month:"short"}),qty:18+((i*31+state.movements.length*3)%90)}));
  const max=Math.max(...days.map(x=>x.qty));
  $("trendChart").innerHTML=days.map(x=>`<div class="trend-bar" title="${x.qty} units" style="height:${25+x.qty/max*70}%"><span>${x.label}</span></div>`).join("");
  const locationTotals=LOCATIONS.map(l=>({location:l,quantity:state.inventory.filter(x=>x.location===l).reduce((s,x)=>s+x.quantity,0)}));
  const locMax=Math.max(...locationTotals.map(x=>x.quantity));
  $("locationChart").innerHTML=locationTotals.map(x=>`<div class="bar-row"><header><span>${x.location}</span><strong>${x.quantity.toLocaleString()}</strong></header><div class="bar-track"><div class="bar-fill" style="width:${x.quantity/locMax*100}%"></div></div></div>`).join("");
  const moved={}; state.movements.forEach(x=>moved[x.sku]=(moved[x.sku]||0)+x.quantity);
  $("topSkuList").innerHTML=Object.entries(moved).sort((a,b)=>b[1]-a[1]).slice(0,5).map(([sku,qty],i)=>{
    const p=PRODUCTS.find(x=>x[0]===sku); return `<div class="rank-item"><span class="rank">${i+1}</span><span><strong>${sku}</strong><small>${esc(p?.[1]||"Item")}</small></span><strong>${qty}</strong></div>`;
  }).join("");
  $("recentTable").innerHTML=state.movements.slice(0,8).map(x=>`<tr><td>${x.id}</td><td><span class="pill ${x.type==="TAKE"?"take":"add"}">${x.type}</span></td><td>${x.sku}</td><td>${esc(x.item)}</td><td>${x.quantity}</td><td>${x.location}</td><td><strong>${esc(x.performedByUserId)}</strong></td><td>${x.approvedByUserId?`<strong>${esc(x.approvedByUserId)}</strong>`:"&mdash;"}</td><td>${new Date(x.time).toLocaleString("en-MY",{day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"})}</td></tr>`).join("");
}
function renderInventory(query="") {
  const q=query.toLowerCase().trim();
  $("inventoryTable").innerHTML=state.inventory.filter(x=>!q||[x.sku,x.item,x.category,x.location].some(v=>v.toLowerCase().includes(q))).map(x=>{
    const low=x.quantity<=x.minimum; return `<tr><td><strong>${x.sku}</strong></td><td>${esc(x.item)}</td><td>${x.category}</td><td>${x.location}</td><td><strong>${x.quantity}</strong></td><td>${x.minimum}</td><td>${money(x.cost)}</td><td>${money(x.quantity*x.cost)}</td><td><span class="pill ${low?"low":"good"}">${low?"LOW":"HEALTHY"}</span></td></tr>`;
  }).join("");
}
function updateSelectors() {
  const products=PRODUCTS.map(x=>`<option value="${x[0]}">${x[0]} — ${esc(x[1])}</option>`).join("");
  const locations=LOCATIONS.map(x=>`<option>${x}</option>`).join("");
  ["movementSku","adjustmentSku"].forEach(id=>$(id).innerHTML=products);
  ["movementLocation","adjustmentLocation"].forEach(id=>$(id).innerHTML=locations);
  updateAvailable();
}
function updateAvailable() {
  const row=state.inventory.find(x=>x.sku===$("movementSku").value&&x.location===$("movementLocation").value);
  $("availableStock").textContent=row?.quantity??0;
}
function renderMovementHistory() {
  const rows=state.movements.filter(x=>x.simulated);
  $("movementHistory").innerHTML=rows.length?rows.map(x=>`<div class="activity"><span class="activity-icon">${x.type==="TAKE"?"−":"+"}</span><span><strong>${x.type} ${x.quantity} · ${x.sku}</strong><small>${esc(x.item)} · ${x.location}<br>${esc(x.remarks)}</small></span><small>${new Date(x.time).toLocaleTimeString("en-MY",{hour:"2-digit",minute:"2-digit"})}</small></div>`).join(""):`<div class="empty">No inventory actions yet.</div>`;
}
function renderRequests() {
  const rows=state.requests.filter(x=>x.status==="PENDING");
  $("approvalExplanation").textContent=session?.role==="admin"
    ?"As Demo Admin, you can approve or reject requests stored in this browser. No server database is changed."
    :"In the real application, requests are received by a Warehouse Administrator. This public demo stores them only in your browser.";
  $("requestList").innerHTML=rows.length?rows.map(x=>`<div class="activity"><span class="activity-icon">⌛</span><span><strong>${x.direction} ${x.quantity} · ${x.sku}</strong><small>${x.location} · ${esc(x.reason)}</small></span>${session?.role==="admin"?`<span class="activity-actions"><button class="mini-button approve" data-approve="${x.id}">Approve</button><button class="mini-button reject" data-reject="${x.id}">Reject</button></span>`:`<span class="pill low">PENDING</span>`}</div>`).join(""):`<div class="empty">No pending adjustment requests.</div>`;
  document.querySelectorAll("[data-approve]").forEach(button=>button.addEventListener("click",()=>reviewRequest(button.dataset.approve,true)));
  document.querySelectorAll("[data-reject]").forEach(button=>button.addEventListener("click",()=>reviewRequest(button.dataset.reject,false)));
}
function reviewRequest(id,approve){
  if(session?.role!=="admin")return showToast("Demo Admin access required.",true);
  const request=state.requests.find(x=>x.id===id&&x.status==="PENDING"); if(!request)return;
  if(approve){
    const row=state.inventory.find(x=>x.sku===request.sku&&x.location===request.location);
    const next=row.quantity+(request.direction==="INCREASE"?request.quantity:-request.quantity);
    if(next<0)return showToast("Cannot approve: insufficient stock.",true);
    row.quantity=next; const product=PRODUCTS.find(x=>x[0]===request.sku);
    state.movements.unshift({id:`ADJ-${Date.now().toString().slice(-8)}`,type:"ADJUSTMENT",sku:request.sku,item:product[1],quantity:request.quantity,location:request.location,performedByUserId:request.requestedByUserId,approvedByUserId:session.employeeId,time:new Date().toISOString(),simulated:true,remarks:`Approved demo request ${request.id}`});
  }
  request.status=approve?"APPROVED":"REJECTED";request.reviewedByUserId=session.employeeId;save();renderAll();showToast(`Request ${request.status.toLowerCase()}.`);
}
function renderAll(){renderDashboard();renderInventory($("inventorySearch").value);renderMovementHistory();renderRequests();updateAvailable();}

function go(view) {
  document.querySelectorAll(".view").forEach(x=>x.classList.toggle("active",x.id===view));
  document.querySelectorAll(".nav-link").forEach(x=>x.classList.toggle("active",x.dataset.view===view));
  const titles={dashboard:"Inventory Dashboard",inventory:"Current Inventory",movement:"Inventory Adjustment",requests:"Adjustment Requests"};
  $("pageTitle").textContent=titles[view]; document.querySelector(".sidebar").classList.remove("open"); history.replaceState(null,"",`#${view}`);
}
document.querySelectorAll("[data-view]").forEach(x=>x.addEventListener("click",()=>go(x.dataset.view)));
document.querySelectorAll("[data-go]").forEach(x=>x.addEventListener("click",()=>go(x.dataset.go)));
$("mobileMenu").addEventListener("click",()=>document.querySelector(".sidebar").classList.toggle("open"));
$("themeToggle").addEventListener("click",()=>{document.body.classList.toggle("dark");localStorage.setItem("inventra-theme",document.body.classList.contains("dark")?"dark":"light");});
if(localStorage.getItem("inventra-theme")==="dark")document.body.classList.add("dark");
$("resetDemo").addEventListener("click",()=>{if(confirm("Reset all browser demo changes?")){state=seededState();save();renderAll();showToast("Demo data reset.");}});
$("signOut").addEventListener("click",()=>{sessionStorage.removeItem(SESSION_KEY);location.reload();});
$("inventorySearch").addEventListener("input",e=>renderInventory(e.target.value));
$("movementSku").addEventListener("change",updateAvailable);$("movementLocation").addEventListener("change",updateAvailable);
$("movementForm").addEventListener("submit",e=>{
  e.preventDefault(); const type=$("movementType").value,sku=$("movementSku").value,location=$("movementLocation").value,quantity=Number($("movementQty").value);
  const row=state.inventory.find(x=>x.sku===sku&&x.location===location); if(type==="TAKE"&&quantity>row.quantity)return showToast(`Insufficient stock. Available: ${row.quantity}`,true);
  row.quantity+=type==="TAKE"?-quantity:quantity; const p=PRODUCTS.find(x=>x[0]===sku);
  state.movements.unshift({id:`SIM-${Date.now().toString().slice(-8)}`,type,sku,item:p[1],quantity,location,performedByUserId:session.employeeId,approvedByUserId:null,time:new Date().toISOString(),simulated:true,remarks:$("movementRemarks").value.trim()});
  save();e.target.reset();updateSelectors();renderAll();showToast(`${type} inventory action recorded.`);
});
$("adjustmentForm").addEventListener("submit",e=>{
  e.preventDefault(); state.requests.unshift({id:`ADJ-${Date.now().toString().slice(-8)}`,sku:$("adjustmentSku").value,location:$("adjustmentLocation").value,direction:$("adjustmentDirection").value,quantity:Number($("adjustmentQty").value),reason:$("adjustmentReason").value.trim(),status:"PENDING",requestedByUserId:session.employeeId,reviewedByUserId:null});
  save();e.target.reset();updateSelectors();renderAll();showToast("Adjustment submitted for admin approval.");
});
updateSelectors();renderAll();go(location.hash.slice(1)||"dashboard");
function openSession(account,id){
  session={employeeId:id,name:account.name,role:account.role,initials:account.initials};
  sessionStorage.setItem(SESSION_KEY,JSON.stringify(session));
  $("profileName").textContent=account.name;$("profileInitials").textContent=account.initials;
  $("profileRole").textContent=account.role==="admin"?"Demo approval access":"Read-only master data";
  $("loginScreen").classList.add("hidden");document.body.classList.remove("locked");renderAll();
}
$("loginForm").addEventListener("submit",event=>{
  event.preventDefault();const id=$("loginId").value.trim().toUpperCase(),account=DEMO_ACCOUNTS[id];
  $("loginError").classList.remove("visible");
  if(!account||$("loginPassword").value!==account.password){
    $("loginError").textContent="Employee ID or password is incorrect. Use the Demo User button below.";
    $("loginError").classList.add("visible");
    return showToast("Invalid demo Employee ID or password.",true);
  }
  openSession(account,id);
});
$("demoUserLogin").addEventListener("click",()=>{
  $("loginId").value="USER001";$("loginPassword").value="DemoUser@123";
  $("loginError").classList.remove("visible");
  openSession(DEMO_ACCOUNTS.USER001,"USER001");
});
document.body.classList.add("locked");
try {
  const stored=JSON.parse(sessionStorage.getItem(SESSION_KEY));
  if(stored&&DEMO_ACCOUNTS[stored.employeeId])openSession(DEMO_ACCOUNTS[stored.employeeId],stored.employeeId);
} catch { sessionStorage.removeItem(SESSION_KEY); }
