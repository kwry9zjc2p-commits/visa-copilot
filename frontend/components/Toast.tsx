"use client";
import { useState, useEffect } from "react";
export function Toast({message,type}:{message:string,type:"success"|"error"}){
  if(!message) return null;
  return(<div className={`fixed bottom-4 right-4 p-4 rounded shadow-lg text-white ${type==="success"?"bg-green-600":"bg-red-600"}`}>{message}</div>);
}
