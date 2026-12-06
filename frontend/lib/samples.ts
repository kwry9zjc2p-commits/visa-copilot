import type { Locale } from "./i18n";

/**
 * Clearly fictitious test inputs. They only use reserved example.com addresses and
 * "Société Exemple"-style names so they cannot be mistaken for real personal data.
 */
const SAMPLES: Record<string, { fr: string; en: string }> = {
  quote_reply: {
    fr: "Bonjour,\nSociété Exemple Import souhaite recevoir un devis pour 500 kg de dattes Deglet Nour\net 200 cartons d'huile d'olive, livraison CIF Marseille, à destination de France.\nMerci de répondre avant le 15/03/2027.\nContact : achats@example.com",
    en: "Hello,\nExample Imports Ltd would like a quote for 500 kg of Deglet Nour dates\nand 200 cartons of olive oil, delivery CIF Marseille, destination France.\nPlease reply before 15/03/2027.\nContact: purchasing@example.com",
  },
  order_extraction: {
    fr: "Bon de commande n° PO-2027-014\nSociété Exemple Trading\n1 000 kg de dattes, 40 cartons de harissa. Total 12 500 EUR. Incoterm FOB Rades.\nPaiement à 30 jours fin de mois. Livraison souhaitée le 20/04/2027.",
    en: "Purchase order no. PO-2027-014\nExample Trading Ltd\n1,000 kg of dates, 40 cartons of harissa. Total 12,500 EUR. Incoterm FOB Rades.\nPayment 30 days end of month. Requested delivery 20/04/2027.",
  },
  missing_documents: {
    fr: "Ci-joint la facture commerciale et la packing list pour la commande PO-77.\nContact : transit@example.com",
    en: "Please find attached the commercial invoice and the packing list for order PO-77.\nContact: forwarder@example.com",
  },
  legal_intake_triage: {
    fr: "Bonjour, je vous écris au sujet d'un litige fictif avec la Société Exemple. Mon employeur m'a notifié un licenciement le 02/02/2027. C'est urgent, l'audience est bientôt.\nContact : client@example.com",
    en: "Hello, I am writing about a fictitious dispute with Example Company. My employer notified me of a dismissal on 02/02/2027. It is urgent, the hearing is soon.\nContact: client@example.com",
  },
};

export function sampleFor(templateId: string, locale: Locale): string {
  const sample = SAMPLES[templateId];
  if (!sample) return "";
  return locale === "en" ? sample.en : sample.fr;
}
