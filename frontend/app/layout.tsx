import "./globals.css";
import Link from "next/link";
import { ToastProvider } from "../context/ToastContext";
import { LocaleProvider } from "../context/LocaleContext";
export const metadata = { title: "Visa Copilot", description: "Assistant IA de préparation de dossier de visa" };
export default function RootLayout({children}:{children:React.ReactNode}){
  return(<html lang="fr"><body className="bg-gray-50 min-h-screen">
    <LocaleProvider><ToastProvider>
      <nav className="bg-white shadow p-4 flex justify-between items-center">
        <Link href="/" className="font-bold text-blue-600">Visa Copilot</Link>
        <div className="space-x-4">
          <Link href="/" className="text-gray-700 hover:text-blue-600">Accueil</Link>
          <Link href="/admin" className="text-gray-700 hover:text-blue-600">Admin</Link>
          <Link href="/login" className="text-gray-700 hover:text-blue-600">Connexion</Link>
        </div>
      </nav>
      <main className="p-8 max-w-2xl mx-auto">{children}</main>
    </ToastProvider></LocaleProvider>
  </body></html>);
}
