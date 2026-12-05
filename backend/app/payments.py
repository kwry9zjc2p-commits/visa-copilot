from abc import ABC,abstractmethod
class PaymentProvider(ABC):
    @abstractmethod
    def create_intent(self,amount:int,currency:str,metadata:dict)->dict: pass
    @abstractmethod
    def confirm(self,intent_id:str)->dict: pass
class DemoProvider(PaymentProvider):
    """Mode démo — aucun paiement réel, aucune donnée de carte."""
    def create_intent(self,amount:int,currency:str,metadata:dict)->dict:
        return {"intent_id":f"demo_{metadata.get('application_id')}","status":"pending","provider":"demo"}
    def confirm(self,intent_id:str)->dict:
        return {"intent_id":intent_id,"status":"paid","provider":"demo"}
class StripeProvider(PaymentProvider):
    """À brancher plus tard — nécessite un compte Stripe et une clé API."""
    def __init__(self,api_key:str): self.api_key=api_key
    def create_intent(self,amount:int,currency:str,metadata:dict)->dict:
        raise NotImplementedError("Stripe non configuré")
    def confirm(self,intent_id:str)->dict:
        raise NotImplementedError("Stripe non configuré")
_provider:PaymentProvider=DemoProvider()
def set_provider(p:PaymentProvider): global _provider;_provider=p
def get_provider()->PaymentProvider: return _provider
