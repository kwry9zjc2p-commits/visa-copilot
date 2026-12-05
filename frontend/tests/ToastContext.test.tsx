import React from "react";
import { render, screen, act, fireEvent } from "@testing-library/react";
import "@testing-library/jest-dom";
import { ToastProvider, useToast } from "../context/ToastContext";

function TestComponent({type}:{type:"success"|"error"|"info"|"warning"}){
  const {showToast}=useToast();
  return(<button onClick={()=>showToast("Test message",type)}>Trigger</button>);
}
function CloseComponent(){
  const {showToast,closeToast}=useToast();
  return(<>
    <button onClick={()=>showToast("Closable","success")}>Trigger</button>
    <button onClick={closeToast}>Close</button>
  </>);
}

describe("ToastContext",()=>{
  it("shows toast on showToast",()=>{
    render(<ToastProvider><TestComponent type="success"/></ToastProvider>);
    act(()=>{screen.getByText("Trigger").click();});
    expect(screen.getByText("Test message")).toBeInTheDocument();
  });
  it("hides toast after timeout",()=>{
    jest.useFakeTimers();
    render(<ToastProvider><TestComponent type="success"/></ToastProvider>);
    act(()=>{screen.getByText("Trigger").click();});
    expect(screen.getByText("Test message")).toBeInTheDocument();
    act(()=>{jest.advanceTimersByTime(3000);});
    expect(screen.queryByText("Test message")).not.toBeInTheDocument();
    jest.useRealTimers();
  });
  it("shows info toast",()=>{
    render(<ToastProvider><TestComponent type="info"/></ToastProvider>);
    act(()=>{screen.getByText("Trigger").click();});
    expect(screen.getByText("Test message")).toBeInTheDocument();
  });
  it("shows warning toast",()=>{
    render(<ToastProvider><TestComponent type="warning"/></ToastProvider>);
    act(()=>{screen.getByText("Trigger").click();});
    expect(screen.getByText("Test message")).toBeInTheDocument();
  });
  it("closes toast manually",()=>{
    jest.useFakeTimers();
    render(<ToastProvider><CloseComponent/></ToastProvider>);
    act(()=>{screen.getByText("Trigger").click();});
    expect(screen.getByText("Closable")).toBeInTheDocument();
    act(()=>{fireEvent.click(screen.getByLabelText("Fermer"));});
    act(()=>{jest.advanceTimersByTime(500);});
    expect(screen.queryByText("Closable")).not.toBeInTheDocument();
    jest.useRealTimers();
  });
});
