import { API_URL } from "./api";
export async function loginOrRegister(mode:string,email:string,password:string){
  if(mode==="register"){
    const res=await fetch(`${API_URL}/api/auth/register`,{method:"POST",headers:{"Content-Type":"application/json"},credentials:"include",body:JSON.stringify({email,password})});
    return res.ok;
  }
  const res=await fetch(`${API_URL}/api/auth/login`,{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},credentials:"include",body:new URLSearchParams({username:email,password})});
  const data=await res.json();
  if(data.mfa_required) return {mfa_required:true,email};
  return res.ok;
}
export async function verifyMfa(email:string,code:string){
  const res=await fetch(`${API_URL}/api/auth/mfa/verify`,{method:"POST",headers:{"Content-Type":"application/json"},credentials:"include",body:JSON.stringify({email,code})});
  return res.ok;
}
export async function refresh(){
  const res=await fetch(`${API_URL}/api/auth/refresh`,{method:"POST",credentials:"include"});
  return res.ok;
}
export async function logout(){
  await fetch(`${API_URL}/api/auth/logout`,{method:"POST",credentials:"include"});
}
export async function authedFetch(url:string,options:RequestInit={}){
  let res=await fetch(url,{...options,credentials:"include"});
  if(res.status===401){
    const ok=await refresh();
    if(ok) res=await fetch(url,{...options,credentials:"include"});
  }
  return res;
}
