from fastapi import APIRouter, HTTPException, status, Depends, Body
from models import User, SubscriptionPlan
from routes.auth import get_current_user
from database import get_database
import stripe
import os
from datetime import datetime, timezone, timedelta
import logging
from enum import Enum
from pydantic import BaseModel

class BillingInterval(str, Enum):
    MONTHLY = "monthly"
    YEARLY = "yearly"

class Currency(str, Enum):
    USD = "usd"
    EUR = "eur"

class CheckoutRequest(BaseModel):
    plan: SubscriptionPlan
    currency: Currency
    interval: BillingInterval

router = APIRouter()
logger = logging.getLogger(__name__)

stripe.api_key = os.environ.get('STRIPE_SECRET_KEY', 'sk_test_placeholder')

PRICE_IDS = {
    SubscriptionPlan.STANDARD: {
        Currency.USD: {
            BillingInterval.MONTHLY: os.environ.get("STRIPE_STANDARD_USD_MONTHLY_PRICE_ID", ""),
            BillingInterval.YEARLY: os.environ.get("STRIPE_STANDARD_USD_YEARLY_PRICE_ID", ""),
        },
        Currency.EUR: {
            BillingInterval.MONTHLY: os.environ.get("STRIPE_STANDARD_EUR_MONTHLY_PRICE_ID", ""),
            BillingInterval.YEARLY: os.environ.get("STRIPE_STANDARD_EUR_YEARLY_PRICE_ID", ""),
        },
    },
    SubscriptionPlan.PRO: {
        Currency.USD: {
            BillingInterval.MONTHLY: os.environ.get("STRIPE_PRO_USD_MONTHLY_PRICE_ID", ""),
            BillingInterval.YEARLY: os.environ.get("STRIPE_PRO_USD_YEARLY_PRICE_ID", ""),
        },
        Currency.EUR: {
            BillingInterval.MONTHLY: os.environ.get("STRIPE_PRO_EUR_MONTHLY_PRICE_ID", ""),
            BillingInterval.YEARLY: os.environ.get("STRIPE_PRO_EUR_YEARLY_PRICE_ID", ""),
        },
    },
    SubscriptionPlan.ELITE: {
        Currency.USD: {
            BillingInterval.MONTHLY: os.environ.get("STRIPE_ELITE_USD_MONTHLY_PRICE_ID", ""),
            BillingInterval.YEARLY: os.environ.get("STRIPE_ELITE_USD_YEARLY_PRICE_ID", ""),
        },
        Currency.EUR: {
            BillingInterval.MONTHLY: os.environ.get("STRIPE_ELITE_EUR_MONTHLY_PRICE_ID", ""),
            BillingInterval.YEARLY: os.environ.get("STRIPE_ELITE_EUR_YEARLY_PRICE_ID", ""),
        },
    },
}

@router.post("/create-checkout-session")
async def create_checkout_session(
    request_data: CheckoutRequest,
    current_user: User = Depends(get_current_user),
):
    if request_data.plan == SubscriptionPlan.FREE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot create checkout for free plan"
        )

    try:
        price_id = PRICE_IDS[request_data.plan][request_data.currency][request_data.interval]
    except KeyError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported plan / currency / interval combination"
        )

    if not price_id:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Stripe price ID not configured for this plan / currency / interval"
        )

    try:
        checkout_session = stripe.checkout.Session.create(
            payment_method_types=['card'],
            line_items=[{
                'price': price_id,
                'quantity': 1,
            }],
            mode='subscription',
            success_url=os.environ.get('FRONTEND_URL', 'http://localhost:3000')
            + '/dashboard?success=true',
            cancel_url=os.environ.get('FRONTEND_URL', 'http://localhost:3000')
            + '/dashboard?canceled=true',
            customer_email=current_user.email,
            metadata={
                'user_email': current_user.email,
                'plan': request_data.plan.value,
                'currency': request_data.currency.value,
                'interval': request_data.interval.value,
            }
        )

        return {"checkout_url": checkout_session.url}
    except Exception as e:
        logger.error(f"Error creating checkout session: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create checkout session: {str(e)}"
        )

@router.post("/webhook")
async def stripe_webhook(payload: dict):
    event_type = payload.get('type')
    
    if event_type == 'checkout.session.completed':
        session = payload.get('data', {}).get('object', {})
        user_email = session.get('metadata', {}).get('user_email')
        plan = session.get('metadata', {}).get('plan')
        
        if user_email and plan:
            db = await get_database()
            session = event["data"]["object"]
            subscription_id = session.get("subscription")

            expires_at_iso = None
            if subscription_id:
                try:
                    stripe_sub = stripe.Subscription.retrieve(subscription_id)
                    current_period_end = stripe_sub["current_period_end"]  # Unix timestamp (seconds)
                    expires_at = datetime.fromtimestamp(current_period_end, tz=timezone.utc)
                    expires_at_iso = expires_at.isoformat()
                except Exception as e:
                    logger.error(f"Failed to retrieve Stripe subscription {subscription_id}: {e}")

            if not expires_at_iso:
                # Fallback: 30 days from now if Stripe retrieval failed
                expires_at_iso = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()

            await db.users.update_one(
                {"email": user_email},
                {
                    "$set": {
                        "subscription_plan": plan,
                        "subscription_expires_at": expires_at_iso,
                    }
                }
            )
            logger.info(f"Updated subscription for {user_email} to {plan}")
    
    return {"status": "success"}

@router.get("/current")
async def get_current_subscription(current_user: User = Depends(get_current_user)):
    return {
        "plan": current_user.subscription_plan,
        "expires_at": current_user.subscription_expires_at
    }