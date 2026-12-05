"use client";
import { createContext, useContext, useState, ReactNode } from "react";
type ToastType="success"|"error"|"info"|"warning";
type Toast={message:string,type:ToastType,visible:boolean};
type ToastContextType={showToast:(message:string,type:ToastType)=>void,closeToast:()=>void};
const ToastContext=createContext<ToastContextType|undefined>(undefined);
export function ToastProvider({children}:{children:ReactNode}){
  const [toast,setToast]=useState<Toast>({message:"",type:"success",visible:false});
  const showToast=(message:string,type:ToastType)=>{
    setToast({message,type,visible:true});
    setTimeout(()=>setToast(t=>({...t,visible:false})),2500);
    setTimeout(()=>setToast({message:"",type:"success",visible:false}),3000);
  };
  const closeToast=()=>{
    setToast(t=>({...t,visible:false}));
    setTimeout(()=>setToast({message:"",type:"success",visible:false}),500);
  };
  return(<ToastContext.Provider value={{showToast,closeToast}}>
    {children}
    {toast.message && (<div role={toast.type==="error"?"alert":"status"} aria-live={toast.type==="error"?"assertive":"polite"} aria-atomic="true" className={`fixed bottom-4 right-4 z-50 flex max-w-[calc(100vw-2rem)] items-center gap-3 rounded-xl p-4 text-white shadow-lg transition-all duration-500 ${toast.type==="success"?"bg-green-700":toast.type==="error"?"bg-red-700":toast.type==="info"?"bg-blue-700":"bg-amber-700"} ${toast.visible?"translate-y-0 opacity-100":"translate-y-4 opacity-0"}`}>
      {toast.type==="success" && (<svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M5 13l4 4L19 7"/></svg>)}
      {toast.type==="error" && (<svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12"/></svg>)}
      {toast.type==="info" && (<svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>)}
      {toast.type==="warning" && (<svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/></svg>)}
      <span>{toast.message}</span>
      <button onClick={closeToast} className="ml-2 rounded p-1 text-white hover:opacity-75 focus-visible:ring-white" aria-label="Fermer">
        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M6 18L18 6M6 6l12 12"/></svg>
      </button>
    </div>)}
  </ToastContext.Provider>);
}
export function useToast(){
  const ctx=useContext(ToastContext);
  if(!ctx) throw new Error("useToast must be used within ToastProvider");
  return ctx;
}
