"use client";
import { useState } from "react";
import { authedFetch } from "../lib/auth";
import { API_URL } from "../lib/api";
import { useToast } from "../context/ToastContext";
export function DocumentUpload(){
  const [file,setFile]=useState<File|null>(null);
  const [uploading,setUploading]=useState(false);
  const {showToast}=useToast();
  async function handleUpload(){
    if(!file) return;
    setUploading(true);
    const fd=new FormData();
    fd.append("file",file);
    const res=await authedFetch(`${API_URL}/api/documents/upload`,{method:"POST",body:fd});
    setUploading(false);
    if(res.ok){showToast("Document importé","success");setFile(null);}
    else{const err=await res.json();showToast(err.detail||"Échec de l'import","error");}
  }
  return(<div className="space-y-2">
    <input type="file" accept=".pdf,.jpg,.jpeg,.png" onChange={e=>setFile(e.target.files?.[0]||null)} className="border rounded p-2"/>
    <button onClick={handleUpload} disabled={!file||uploading} className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700 disabled:opacity-50">
      {uploading?"Import...":"Importer"}
    </button>
  </div>);
}
