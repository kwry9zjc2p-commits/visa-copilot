import "./globals.css";
import { ToastProvider } from "../context/ToastContext";
import { LocaleProvider } from "../context/LocaleContext";
import { SiteHeader } from "../components/SiteHeader";
import { SiteFooter } from "../components/SiteFooter";
export const metadata = { title: "Visa Copilot", description: "Assistant IA de préparation de dossier de visa" };
export default function RootLayout({children}:{children:React.ReactNode}){
  return(<html lang="fr"><body className="min-h-screen bg-slate-50 text-slate-900 antialiased">
    <LocaleProvider><ToastProvider><div className="flex min-h-screen flex-col">
      <SiteHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6 sm:py-10">{children}</main>
      <SiteFooter />
    </div></ToastProvider></LocaleProvider>
  </body></html>);
}
