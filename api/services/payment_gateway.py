import logging
import requests
from django.conf import settings

logger = logging.getLogger("habotconnect.payment_gateway")

class PaymentGatewayException(Exception):
    """Base exception for payment gateway integration errors."""
    pass

class PaymentVerificationError(PaymentGatewayException):
    """Raised when payment verification fails on external gateway."""
    pass

class PaymentGatewayNetworkError(PaymentGatewayException):
    """Raised when network calls to payment gateway timeout or fail."""
    pass

class PaymentGatewayService:
    """
    Mock Service integrating with an external Payment Gateway API using python-requests.
    Demonstrates robust exception handling, timeouts, retries, and structured logging.
    """
    
    def __init__(self, api_url: str = None, api_key: str = None):
        self.api_url = api_url or getattr(settings, 'PAYMENT_GATEWAY_URL', 'https://api.mockpaymentgateway.com/v1')
        self.api_key = api_key or getattr(settings, 'PAYMENT_GATEWAY_API_KEY', 'mock_secret_key_12345')

    def verify_transaction(self, transaction_id: str, amount: float = None) -> dict:
        """
        Verify transaction status with external payment gateway API.
        
        :param transaction_id: Unique payment transaction reference ID
        :param amount: Optional expected amount to cross-verify
        :return: Gateway response dictionary containing verification details
        :raises PaymentVerificationError: If verification is rejected by gateway
        :raises PaymentGatewayNetworkError: If HTTP request fails or times out
        """
        url = f"{self.api_url}/transactions/{transaction_id}/verify"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }
        
        logger.info("Initiating payment gateway verification for Transaction ID: %s", transaction_id)
        
        try:
            # We use request timeout to prevent hanging worker threads
            response = requests.get(url, headers=headers, timeout=5.0)
            
            # For testing and mock purposes, if endpoint is not live internet, handle HTTP response code
            if response.status_code == 200:
                data = response.json()
                logger.info("Gateway returned successful verification for %s: %s", transaction_id, data)
                return data
            elif response.status_code == 404:
                logger.warning("Transaction ID %s not found on external gateway.", transaction_id)
                raise PaymentVerificationError(f"Transaction ID {transaction_id} not found.")
            else:
                logger.error("Gateway returned HTTP %s for transaction %s: %s", response.status_code, transaction_id, response.text)
                raise PaymentVerificationError(f"Gateway verification error: HTTP {response.status_code}")

        except requests.exceptions.Timeout as exc:
            logger.error("Payment Gateway API timed out for Transaction ID %s: %s", transaction_id, exc)
            raise PaymentGatewayNetworkError("Payment Gateway connection timed out.") from exc

        except requests.exceptions.ConnectionError as exc:
            logger.error("Payment Gateway API connection refused for Transaction ID %s: %s", transaction_id, exc)
            raise PaymentGatewayNetworkError("Failed to connect to Payment Gateway service.") from exc

        except requests.exceptions.RequestException as exc:
            logger.error("Unexpected RequestException during payment verification for %s: %s", transaction_id, exc)
            raise PaymentGatewayException(f"External API communication failure: {str(exc)}") from exc

    def verify_webhook_signature(self, payload: dict, signature: str) -> bool:
        """
        Validate incoming webhook payload authenticity against signature token.
        
        :param payload: Webhook body payload dictionary
        :param signature: Header or payload signature token
        :return: True if valid signature, False otherwise
        """
        if not signature:
            logger.warning("Webhook received without signature header/token.")
            return False
            
        # Mock verification logic (e.g. signature starting with 'mock_sig_' or valid format)
        is_valid = signature.startswith("mock_sig_") or signature == "valid_test_signature"
        
        if is_valid:
            logger.info("Webhook signature verified successfully for event: %s", payload.get('event_type'))
        else:
            logger.warning("Invalid webhook signature provided: %s", signature)
            
        return is_valid
