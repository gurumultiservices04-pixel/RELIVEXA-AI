import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const $ = (id) => document.getElementById(id);
let token = localStorage.getItem("relivexa_token") || "";
let authMode = "login", generationMode = "text", selectedFile = null;
let currentProject = null, renderer = null, scene = null, camera = null, controls = null, pollHandle = null;

function toast(msg){const el=$("toast");el.textContent=msg;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),3000)}
async function api(path, options={}) {
  const headers = {...(options.headers||{})};
  if(token) headers.Authorization = `Bearer ${token}`;
  if(options.body && !(options.body instanceof FormData)) headers["Content-Type"]="application/json";
  const res=await fetch(path,{...options,headers});
  const data=await res.json().catch(()=>({detail:"Unexpected server response"}));
  if(!res.ok) throw new Error(data.detail || "Request failed");
  return data;
}
function showAuth(){ $("authView").classList.remove("hidden");$("appView").classList.add("hidden"); }
async function showApp(){
  try{const me=await api("/api/me");$("userEmail").textContent=me.role==="owner"?`${me.email} · OWNER`:me.email;$("authView").classList.add("hidden");$("appView").classList.remove("hidden");await loadProjects();}
  catch(e){token="";localStorage.removeItem("relivexa_token");showAuth();}
}
document.querySelectorAll("[data-auth]").forEach(b=>b.addEventListener("click",()=>{authMode=b.dataset.auth;document.querySelectorAll("[data-auth]").forEach(x=>x.classList.toggle("active",x===b));$("authSubmit").textContent=authMode==="login"?"Sign in":"Create account";$("authMessage").textContent="";$("ownerKeyWrap").classList.toggle("hidden",authMode!=="register");}));
$("authForm").addEventListener("submit",async e=>{e.preventDefault();$("authMessage").textContent="";try{const data=await api(`/api/auth/${authMode}`,{method:"POST",body:JSON.stringify({email:$("email").value,password:$("password").value,owner_setup_key:$("ownerSetupKey").value||null})});token=data.token;localStorage.setItem("relivexa_token",token);await showApp();}catch(err){$("authMessage").textContent=err.message;}});
$("logout").onclick=()=>{token="";localStorage.removeItem("relivexa_token");showAuth();};
function navigate(page){$("createPage").classList.toggle("hidden",page!=="create");$("projectsPage").classList.toggle("hidden",page!=="projects");$("pageTitle").textContent=page==="create"?"Create something new":"My projects";document.querySelectorAll(".nav[data-page]").forEach(b=>b.classList.toggle("active",b.dataset.page===page));if(page==="projects")loadProjects();}
document.querySelectorAll("[data-page]").forEach(b=>b.addEventListener("click",()=>navigate(b.dataset.page)));
document.querySelectorAll("[data-mode]").forEach(b=>b.addEventListener("click",()=>{generationMode=b.dataset.mode;document.querySelectorAll("[data-mode]").forEach(x=>x.classList.toggle("active",x===b));$("textMode").classList.toggle("hidden",generationMode!=="text");$("imageMode").classList.toggle("hidden",generationMode!=="image");$("generate").innerHTML=generationMode==="text"?"✧ Generate 3D model <span>→</span>":"▧ Generate from image <span>→</span>";}));
$("prompt").addEventListener("input",()=>$("charCount").textContent=`${$("prompt").value.length} / 1024`);
$("imageFile").addEventListener("change",e=>{selectedFile=e.target.files[0];if(!selectedFile)return;const url=URL.createObjectURL(selectedFile);$("imagePreview").src=url;$("imagePreview").classList.remove("hidden");});
$("generate").onclick=async()=>{
  $("generateMessage").textContent="";
  try{
    let data;
    if(generationMode==="text"){const prompt=$("prompt").value.trim();if(prompt.length<4)throw new Error("Please enter a more detailed prompt.");data=await api("/api/generate/text",{method:"POST",body:JSON.stringify({prompt})});}
    else{if(!selectedFile)throw new Error("Please choose an image first.");const form=new FormData();form.append("image",selectedFile);data=await api("/api/generate/image",{method:"POST",body:form});}
    currentProject=data;renderProject(data);toast("Generation started.");await loadProjects();watchProject(data.id);
  }catch(e){$("generateMessage").textContent=e.message;}
};
function initViewer(){
  const host=$("viewer");host.innerHTML="";
  const w=host.clientWidth,h=host.clientHeight;
  scene=new THREE.Scene();scene.background=new THREE.Color(0x111522);
  camera=new THREE.PerspectiveCamera(45,w/h,.1,1000);camera.position.set(3,2.2,4);
  renderer=new THREE.WebGLRenderer({antialias:true,alpha:false});renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.setSize(w,h);renderer.outputColorSpace=THREE.SRGBColorSpace;host.appendChild(renderer.domElement);
  scene.add(new THREE.HemisphereLight(0xffffff,0x30334c,2));
  const light=new THREE.DirectionalLight(0xffffff,2.5);light.position.set(4,6,5);scene.add(light);
  controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;
  const grid=new THREE.GridHelper(8,16,0x45415f,0x292d40);grid.position.y=-1.1;scene.add(grid);
  const mat=new THREE.MeshStandardMaterial({color:0x9b83e6,metalness:.35,roughness:.35});
  const placeholder=new THREE.Mesh(new THREE.IcosahedronGeometry(1,2),mat);scene.add(placeholder);
  function animate(){if(!renderer)return;requestAnimationFrame(animate);controls.update();renderer.render(scene,camera);}animate();
}
async function loadModel(url){
  if(!url)return;
  if(!renderer)initViewer();
  const loader=new GLTFLoader();
  try{const gltf=await loader.loadAsync(url);while(scene.children.length>3)scene.remove(scene.children[scene.children.length-1]);scene.add(gltf.scene);$("viewerStatus").textContent="Model loaded";$("modelDownloads").innerHTML=`<a href="${url}" target="_blank" rel="noopener">Open model file ↗</a>`;$("modelDownloads").classList.remove("hidden");}
  catch(e){$("viewerStatus").textContent="Model link ready";$("modelDownloads").innerHTML=`<a href="${url}" target="_blank" rel="noopener">Download generated model ↗</a>`;$("modelDownloads").classList.remove("hidden");}
}
function renderProject(p){
  $("viewerStatus").textContent=p.status==="success"?"Generation complete":`Status: ${p.status}`;
  if(p.preview_url){$("viewer").innerHTML=`<img src="${p.preview_url}" style="width:100%;height:100%;object-fit:contain">`;}
  if(p.model_url)loadModel(p.model_url);
}
function watchProject(id){
  if(pollHandle)clearInterval(pollHandle);
  let count=0;
  pollHandle=setInterval(async()=>{try{const p=await api(`/api/projects/${id}/refresh`);currentProject=p;renderProject(p);await loadProjects();count++;if(["success","failed","cancelled"].includes(p.status)||count>100){clearInterval(pollHandle);if(p.status==="failed")toast(p.error_message||"Generation failed.");else if(p.status==="success")toast("Your 3D model is ready.");}}catch(e){clearInterval(pollHandle);toast(e.message);}},4000);
}
function card(p){const el=document.createElement("div");el.className="project-card";el.innerHTML=`<span class="project-status">${p.status} · ${p.mode} to 3D</span><h4></h4><p>${new Date(p.created_at).toLocaleString()}</p><div class="project-actions"><button class="open">View</button><button class="delete">Delete</button></div>`;el.querySelector("h4").textContent=p.title;el.querySelector(".open").onclick=()=>{navigate("create");currentProject=p;renderProject(p);if(!["success","failed","cancelled"].includes(p.status))watchProject(p.id);};el.querySelector(".delete").onclick=async()=>{if(!confirm("Delete this project?"))return;try{await api(`/api/projects/${p.id}`,{method:"DELETE"});await loadProjects();toast("Project deleted.");}catch(e){toast(e.message);}};return el;}
async function loadProjects(){try{const data=await api("/api/projects");$("recentProjects").innerHTML="";$("allProjects").innerHTML="";if(!data.length){$("recentProjects").innerHTML='<div class="empty-card">No projects yet. Create your first 3D model.</div>';$("allProjects").innerHTML='<div class="empty-card">Your project library is empty.</div>';return;}data.slice(0,4).forEach(p=>$("recentProjects").appendChild(card(p)));data.forEach(p=>$("allProjects").appendChild(card(p)));}catch(e){toast(e.message);}}
if(token)showApp();else showAuth();
window.addEventListener("resize",()=>{if(renderer&&camera){const host=$("viewer");camera.aspect=host.clientWidth/host.clientHeight;camera.updateProjectionMatrix();renderer.setSize(host.clientWidth,host.clientHeight);}});
