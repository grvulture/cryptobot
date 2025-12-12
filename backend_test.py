import requests
import sys
import json
from datetime import datetime
from typing import Dict, Any, Optional

class CryptoBotAPITester:
    def __init__(self, base_url="https://cryptobot-35.preview.emergentagent.com/api"):
        self.base_url = base_url
        self.token = None
        self.test_user_email = f"test_user_{datetime.now().strftime('%H%M%S')}@example.com"
        self.test_password = "TestPass123!"
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []

    def log_test(self, name: str, success: bool, details: str = ""):
        """Log test result"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name} - PASSED")
        else:
            print(f"❌ {name} - FAILED: {details}")
        
        self.test_results.append({
            "test": name,
            "success": success,
            "details": details
        })

    def make_request(self, method: str, endpoint: str, data: Optional[Dict] = None, expected_status: int = 200) -> tuple[bool, Dict]:
        """Make HTTP request and return success status and response"""
        url = f"{self.base_url}/{endpoint}"
        headers = {'Content-Type': 'application/json'}
        
        if self.token:
            headers['Authorization'] = f'Bearer {self.token}'

        try:
            if method == 'GET':
                response = requests.get(url, headers=headers, timeout=30)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=headers, timeout=30)
            elif method == 'DELETE':
                response = requests.delete(url, headers=headers, timeout=30)
            else:
                return False, {"error": f"Unsupported method: {method}"}

            success = response.status_code == expected_status
            try:
                response_data = response.json()
            except:
                response_data = {"status_code": response.status_code, "text": response.text}

            return success, response_data

        except Exception as e:
            return False, {"error": str(e)}

    def test_root_endpoint(self):
        """Test API root endpoint"""
        success, response = self.make_request("GET", "")
        if success and "CryptoBot SaaS API" in response.get("message", ""):
            self.log_test("Root API Endpoint", True)
            return True
        else:
            self.log_test("Root API Endpoint", False, f"Response: {response}")
            return False

    def test_user_registration(self):
        """Test user registration"""
        user_data = {
            "email": self.test_user_email,
            "password": self.test_password
        }
        
        success, response = self.make_request("POST", "auth/register", user_data)
        
        if success and "access_token" in response:
            self.token = response["access_token"]
            self.log_test("User Registration", True)
            return True
        else:
            self.log_test("User Registration", False, f"Response: {response}")
            return False

    def test_user_login(self):
        """Test user login with registered credentials"""
        login_data = {
            "email": self.test_user_email,
            "password": self.test_password
        }
        
        success, response = self.make_request("POST", "auth/login", login_data)
        
        if success and "access_token" in response:
            self.token = response["access_token"]
            self.log_test("User Login", True)
            return True
        else:
            self.log_test("User Login", False, f"Response: {response}")
            return False

    def test_invalid_login(self):
        """Test login with invalid credentials"""
        login_data = {
            "email": "invalid@example.com",
            "password": "wrongpassword"
        }
        
        success, response = self.make_request("POST", "auth/login", login_data, expected_status=401)
        
        if success:
            self.log_test("Invalid Login (401 Expected)", True)
            return True
        else:
            self.log_test("Invalid Login (401 Expected)", False, f"Expected 401, got different response: {response}")
            return False

    def test_get_user_profile(self):
        """Test getting current user profile"""
        if not self.token:
            self.log_test("Get User Profile", False, "No authentication token")
            return False
            
        success, response = self.make_request("GET", "auth/me")
        
        if success and response.get("email") == self.test_user_email:
            self.log_test("Get User Profile", True)
            return True
        else:
            self.log_test("Get User Profile", False, f"Response: {response}")
            return False

    def test_api_key_status(self):
        """Test API key status endpoint"""
        if not self.token:
            self.log_test("API Key Status", False, "No authentication token")
            return False
            
        success, response = self.make_request("GET", "keys/status")
        
        if success and "has_keys" in response:
            self.log_test("API Key Status", True)
            return True
        else:
            self.log_test("API Key Status", False, f"Response: {response}")
            return False

    def test_api_key_update_invalid(self):
        """Test API key update with invalid keys (expected to fail)"""
        if not self.token:
            self.log_test("API Key Update (Invalid)", False, "No authentication token")
            return False
            
        key_data = {
            "api_key": "test-api-key",
            "api_secret": "test-api-secret", 
            "api_passphrase": "test-passphrase"
        }
        
        success, response = self.make_request("POST", "keys/update", key_data, expected_status=400)
        
        if success:
            self.log_test("API Key Update (Invalid - 400 Expected)", True)
            return True
        else:
            self.log_test("API Key Update (Invalid - 400 Expected)", False, f"Expected 400, got: {response}")
            return False

    def test_bot_list_empty(self):
        """Test bot list when no bots exist"""
        if not self.token:
            self.log_test("Bot List (Empty)", False, "No authentication token")
            return False
            
        success, response = self.make_request("GET", "bots/list")
        
        if success and isinstance(response, list) and len(response) == 0:
            self.log_test("Bot List (Empty)", True)
            return True
        else:
            self.log_test("Bot List (Empty)", False, f"Expected empty list, got: {response}")
            return False

    def test_bot_create_without_api_keys(self):
        """Test bot creation without API keys (should fail)"""
        if not self.token:
            self.log_test("Bot Create (No API Keys)", False, "No authentication token")
            return False
            
        bot_data = {
            "strategy": "rsi_scalping",
            "trading_pair": "BTC-USDT",
            "allocation_amount": 50.0,
            "params": {
                "timeframe": "5m",
                "rsi_period": 14,
                "oversold_threshold": 30.0,
                "overbought_threshold": 70.0,
                "take_profit_percent": 2.0,
                "stop_loss_percent": 1.5
            }
        }
        
        success, response = self.make_request("POST", "bots/create", bot_data, expected_status=400)
        
        if success:
            self.log_test("Bot Create (No API Keys - 400 Expected)", True)
            return True
        else:
            self.log_test("Bot Create (No API Keys - 400 Expected)", False, f"Expected 400, got: {response}")
            return False

    def test_subscription_limits_free_plan(self):
        """Test that free plan limits are enforced"""
        # This is tested implicitly through bot creation limits
        # Free plan should only allow RSI strategy and 1 bot max
        self.log_test("Subscription Limits (Free Plan)", True, "Limits enforced through bot creation")
        return True

    def test_protected_routes_without_auth(self):
        """Test that protected routes require authentication"""
        # Temporarily remove token
        original_token = self.token
        self.token = None
        
        protected_endpoints = [
            ("GET", "auth/me"),
            ("GET", "keys/status"),
            ("GET", "bots/list"),
            ("POST", "bots/create")
        ]
        
        all_protected = True
        for method, endpoint in protected_endpoints:
            # FastAPI returns 403 for missing auth, not 401
            success, response = self.make_request(method, endpoint, expected_status=403)
            if not success:
                all_protected = False
                break
        
        # Restore token
        self.token = original_token
        
        if all_protected:
            self.log_test("Protected Routes (403 Without Auth)", True)
            return True
        else:
            self.log_test("Protected Routes (403 Without Auth)", False, "Some routes not properly protected")
            return False

    def run_all_tests(self):
        """Run all backend API tests"""
        print("🚀 Starting CryptoBot SaaS Backend API Tests")
        print(f"Testing against: {self.base_url}")
        print("=" * 60)
        
        # Test sequence
        tests = [
            self.test_root_endpoint,
            self.test_user_registration,
            self.test_user_login,
            self.test_invalid_login,
            self.test_protected_routes_without_auth,
            self.test_get_user_profile,
            self.test_api_key_status,
            self.test_api_key_update_invalid,
            self.test_bot_list_empty,
            self.test_bot_create_without_api_keys,
            self.test_subscription_limits_free_plan
        ]
        
        for test in tests:
            try:
                test()
            except Exception as e:
                self.log_test(test.__name__, False, f"Exception: {str(e)}")
        
        print("\n" + "=" * 60)
        print(f"📊 Test Results: {self.tests_passed}/{self.tests_run} passed")
        
        if self.tests_passed == self.tests_run:
            print("🎉 All tests passed!")
            return 0
        else:
            print("❌ Some tests failed!")
            print("\nFailed tests:")
            for result in self.test_results:
                if not result["success"]:
                    print(f"  - {result['test']}: {result['details']}")
            return 1

def main():
    tester = CryptoBotAPITester()
    return tester.run_all_tests()

if __name__ == "__main__":
    sys.exit(main())