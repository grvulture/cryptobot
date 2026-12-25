from fastapi import APIRouter, HTTPException, status, Depends
from fastapi import Request
from models import User, SubscriptionPlan
from routes.auth import get_current_user
from database import get_database
import stripe
import os
from datetime import datetime, timezone, timedelta
import logging
from enum import Enum
from pydantic import BaseModel, Field
from typing import Optional
import smtplib
from email.mime.text import MIMEText

router = APIRouter(tags=["subscription"])
logger = logging.getLogger(__name__)

stripe.api_key = os.environ.get("STRIPE_SECRET_KEY", "")

class BillingInterval(str, Enum):
    MONTHLY = "monthly"
    YEARLY = "yearly"

class PricingModel(str, Enum):
    """How the user pays for a tier.

    - FLAT: fixed subscription price
    - HYBRID: lower fixed price + commission on profits (handled off-Stripe)
    """
    FLAT = "flat"
    HYBRID = "hybrid"

class Currency(str, Enum):
    USD = "usd"
    EUR = "eur"

class CheckoutRequest(BaseModel):
    plan: SubscriptionPlan
    currency: Currency = Currency.USD
    interval: BillingInterval = BillingInterval.MONTHLY
    pricing_model: PricingModel = PricingModel.FLAT

class TrialCheckoutRequest(BaseModel):
    # Explicitly exclude FREE: the endpoint will reject it.
    plan: SubscriptionPlan
    currency: Currency = Currency.USD
    interval: BillingInterval = BillingInterval.MONTHLY
    pricing_model: PricingModel = PricingModel.FLAT
    trial_days: int = Field(default=3, ge=1, le=30)

PRICE_MAP = {
    # Entry
    SubscriptionPlan.ENTRY: {
        PricingModel.FLAT: {
            Currency.USD: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_ENTRY_USD_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_ENTRY_USD_YEARLY_PRICE_ID", ""),
            },
            Currency.EUR: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_ENTRY_EUR_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_ENTRY_EUR_YEARLY_PRICE_ID", ""),
            },
        },
        PricingModel.HYBRID: {
            Currency.USD: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_ENTRY_HYBRID_USD_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_ENTRY_HYBRID_USD_YEARLY_PRICE_ID", ""),
            },
            Currency.EUR: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_ENTRY_HYBRID_EUR_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_ENTRY_HYBRID_EUR_YEARLY_PRICE_ID", ""),
            },
        },
    },

    # Standard
    SubscriptionPlan.STANDARD: {
        PricingModel.FLAT: {
            Currency.USD: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_STANDARD_USD_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_STANDARD_USD_YEARLY_PRICE_ID", ""),
            },
            Currency.EUR: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_STANDARD_EUR_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_STANDARD_EUR_YEARLY_PRICE_ID", ""),
            },
        },
        PricingModel.HYBRID: {
            Currency.USD: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_STANDARD_HYBRID_USD_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_STANDARD_HYBRID_USD_YEARLY_PRICE_ID", ""),
            },
            Currency.EUR: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_STANDARD_HYBRID_EUR_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_STANDARD_HYBRID_EUR_YEARLY_PRICE_ID", ""),
            },
        },
    },

    # Professional
    SubscriptionPlan.PROFESSIONAL: {
        PricingModel.FLAT: {
            Currency.USD: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_PROFESSIONAL_USD_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_PROFESSIONAL_USD_YEARLY_PRICE_ID", ""),
            },
            Currency.EUR: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_PROFESSIONAL_EUR_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_PROFESSIONAL_EUR_YEARLY_PRICE_ID", ""),
            },
        },
        PricingModel.HYBRID: {
            Currency.USD: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_PROFESSIONAL_HYBRID_USD_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_PROFESSIONAL_HYBRID_USD_YEARLY_PRICE_ID", ""),
            },
            Currency.EUR: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_PROFESSIONAL_HYBRID_EUR_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_PROFESSIONAL_HYBRID_EUR_YEARLY_PRICE_ID", ""),
            },
        },
    },

    # Elite
    SubscriptionPlan.ELITE: {
        PricingModel.FLAT: {
            Currency.USD: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_ELITE_USD_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_ELITE_USD_YEARLY_PRICE_ID", ""),
            },
            Currency.EUR: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_ELITE_EUR_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_ELITE_EUR_YEARLY_PRICE_ID", ""),
            },
        },
        PricingModel.HYBRID: {
            Currency.USD: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_ELITE_HYBRID_USD_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_ELITE_HYBRID_USD_YEARLY_PRICE_ID", ""),
            },
            Currency.EUR: {
                BillingInterval.MONTHLY: os.environ.get("STRIPE_ELITE_HYBRID_EUR_MONTHLY_PRICE_ID", ""),
                BillingInterval.YEARLY: os.environ.get("STRIPE_ELITE_HYBRID_EUR_YEARLY_PRICE_ID", ""),
            },
        },
    },
}

# Commission rates applied to realized profits for HYBRID pricing.
# Adjust as needed per tier.
COMMISSION_RATES = {
    SubscriptionPlan.STARTER: 0.15,
    SubscriptionPlan.ENTRY: 0.15,
    SubscriptionPlan.STANDARD: 0.15,
    SubscriptionPlan.PROFESSIONAL: 0.20,
    SubscriptionPlan.ELITE: 0.20,
    SubscriptionPlan.PERFORMANCE_ONLY: 0.20,
}

GRACE_PERIOD_DAYS = 7


def _get_frontend_base() -> str:
    return os.environ.get("FRONTEND_URL", "http://localhost:3000").rstrip("/")

def _normalize_plan(plan: SubscriptionPlan) -> SubscriptionPlan:
    # Legacy
    if plan == SubscriptionPlan.FREE:
        return SubscriptionPlan.STARTER
    return plan

def _price_id_for(plan: SubscriptionPlan, currency: Currency, interval: BillingInterval, pricing_model: PricingModel) -> str:
    plan = _normalize_plan(plan)
    if plan in (SubscriptionPlan.STARTER, SubscriptionPlan.PERFORMANCE_ONLY):
        return ""
    price_id = PRICE_MAP.get(plan, {}).get(pricing_model, {}).get(currency, {}).get(interval, "")
    return price_id or ""

@router.post("/create-checkout-session")
async def create_checkout_session(
    request_data: CheckoutRequest,
    current_user: User = Depends(get_current_user),
):
    plan = _normalize_plan(request_data.plan)
    if plan in (SubscriptionPlan.STARTER, SubscriptionPlan.PERFORMANCE_ONLY):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This tier does not require a Stripe subscription",
        )

    price_id = _price_id_for(plan, request_data.currency, request_data.interval, request_data.pricing_model)
    if not price_id:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Stripe price ID is not configured")

    try:
        base = _get_frontend_base()
        checkout_session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            mode="subscription",
            line_items=[{"price": price_id, "quantity": 1}],
            success_url=f"{base}/dashboard?success=true",
            cancel_url=f"{base}/dashboard?canceled=true",
            customer_email=current_user.email,
            metadata={
                "user_email": current_user.email,
                "plan": plan.value,
                "currency": request_data.currency.value,
                "interval": request_data.interval.value,
                "pricing_model": request_data.pricing_model.value,
                "is_trial": "false",
            },
        )
        return {"checkout_url": checkout_session.url}
    except Exception as e:
        logger.exception("Error creating checkout session")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to create checkout session: {str(e)}")

@router.post("/create-trial-checkout-session")
async def create_trial_checkout_session(
    request_data: TrialCheckoutRequest,
    current_user: User = Depends(get_current_user),
):
    # Compliance note: we do NOT store card numbers in our DB. Stripe stores the payment method.
    plan = _normalize_plan(request_data.plan)
    if plan in (SubscriptionPlan.STARTER, SubscriptionPlan.PERFORMANCE_ONLY):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Trial is only available for paid tiers")

    db = await get_database()
    user_doc = await db.users.find_one({"email": current_user.email}) or {}
    if user_doc.get("trial_used") is True:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Trial has already been used for this account")

    price_id = _price_id_for(plan, request_data.currency, request_data.interval, request_data.pricing_model)
    if not price_id:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Stripe price ID is not configured")

    try:
        base = _get_frontend_base()
        checkout_session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            mode="subscription",
            line_items=[{"price": price_id, "quantity": 1}],
            subscription_data={
                "trial_period_days": request_data.trial_days,
                "metadata": {
                    "user_email": current_user.email,
                    "plan": plan.value,
                    "currency": request_data.currency.value,
                    "interval": request_data.interval.value,
                    "pricing_model": request_data.pricing_model.value,
                    "is_trial": "true",
                },
            },
            success_url=f"{base}/dashboard?trial=success",
            cancel_url=f"{base}/trial-upgrade?canceled=true",
            customer_email=current_user.email,
            metadata={
                "user_email": current_user.email,
                "plan": plan.value,
                "currency": request_data.currency.value,
                "interval": request_data.interval.value,
                "pricing_model": request_data.pricing_model.value,
                "is_trial": "true",
            },
        )
        return {"checkout_url": checkout_session.url}
    except Exception as e:
        logger.exception("Error creating trial checkout session")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to create trial checkout session: {str(e)}")



@router.post("/create-billing-portal-session")
async def create_billing_portal_session(
    payload: dict,
    current_user: User = Depends(get_current_user),
):
    """Create a Stripe Billing Portal session so the user can manage/cancel their subscription."""
    db = await get_database()
    user_doc = await db.users.find_one({"email": current_user.email})
    if not user_doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    stripe_customer_id = user_doc.get("stripe_customer_id")
    if not stripe_customer_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No Stripe customer found for this account. Please upgrade first.",
        )

    # Optional return_url passed from frontend; fallback to a sensible default
    return_url = None
    if isinstance(payload, dict):
        return_url = payload.get("return_url")
    if not return_url:
        frontend_url = os.environ.get("FRONTEND_URL")
        if not frontend_url:
            # Use first allowed origin if available
            cors_origins = os.environ.get("CORS_ORIGINS", "")
            frontend_url = cors_origins.split(",")[0].strip() if cors_origins else ""
        return_url = (frontend_url.rstrip("/") + "/dashboard") if frontend_url else "https://example.com/"

    try:
        session = stripe.billing_portal.Session.create(
            customer=stripe_customer_id,
            return_url=return_url,
        )
        return {"url": session.url}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/current")
async def get_current_subscription(current_user: User = Depends(get_current_user)):
    return {
        "plan": current_user.subscription_plan,
        "expires_at": current_user.subscription_expires_at,
        "trial_used": getattr(current_user, "trial_used", False),
        "trial_started_at": getattr(current_user, "trial_started_at", None),
        "trial_ends_at": getattr(current_user, "trial_ends_at", None),
    }


class CommissionInvoiceRunResult(BaseModel):
    users_invoiced: int = 0
    total_amount: float = 0.0

@router.post("/commission/run-monthly", response_model=CommissionInvoiceRunResult)
async def run_monthly_commission_invoicing(
    current_user: User = Depends(get_current_user),
):
    """Create and send Stripe invoices for accrued hybrid commissions.

    Intended to be triggered by a monthly cron/automation. For safety, require ADMIN.
    """
    if current_user.role != "admin" and getattr(current_user.role, "value", "") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin only")

    db = await get_database()
    now = datetime.now(timezone.utc)
    due_at = now + timedelta(days=GRACE_PERIOD_DAYS)

    users = await db.users.find(
        {"pricing_model": "hybrid", "commission_accrued": {"$gt": 0}},
        {"_id": 0, "email": 1, "stripe_customer_id": 1, "commission_accrued": 1},
    ).to_list(length=10000)

    users_invoiced = 0
    total = 0.0

    for u in users:
        amount = float(u.get("commission_accrued") or 0.0)
        if amount <= 0:
            continue

        customer_id = u.get("stripe_customer_id")
        if not customer_id:
            try:
                customer = stripe.Customer.create(email=u["email"])
                customer_id = customer.id
                await db.users.update_one({"email": u["email"]}, {"$set": {"stripe_customer_id": customer_id}})
            except Exception:
                logger.exception(f"Failed to create Stripe customer for commission invoice: {u['email']}")
                continue

        try:
            amount_cents = int(round(amount * 100))
            stripe.InvoiceItem.create(
                customer=customer_id,
                amount=amount_cents,
                currency="usd",
                description="Monthly performance commission",
                metadata={"invoice_type": "commission", "user_email": u["email"]},
            )
            invoice = stripe.Invoice.create(
                customer=customer_id,
                auto_advance=True,
                collection_method="send_invoice",
                days_until_due=GRACE_PERIOD_DAYS,
                metadata={"invoice_type": "commission", "user_email": u["email"]},
            )
            stripe.Invoice.send_invoice(invoice.id)

            await db.users.update_one(
                {"email": u["email"]},
                {"$set": {
                    "commission_invoice_id": invoice.id,
                    "commission_invoice_status": "open",
                    "commission_invoice_due_at": due_at.isoformat(),
                    "commission_due": amount,
                    "commission_blocked": False,
                }},
            )
            await db.users.update_one({"email": u["email"]}, {"$set": {"commission_accrued": 0.0}})

            users_invoiced += 1
            total += amount
        except Exception:
            logger.exception(f"Failed to create/send commission invoice for {u['email']}")
            continue

    return CommissionInvoiceRunResult(users_invoiced=users_invoiced, total_amount=total)


@router.post("/webhook")
async def stripe_webhook(request: Request):
    webhook_secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")

    try:
        if webhook_secret:
            event = stripe.Webhook.construct_event(payload=payload, sig_header=sig_header, secret=webhook_secret)
        else:
            # Development fallback: allow unsigned payloads if secret not set.
            event = stripe.Event.construct_from(await request.json(), stripe.api_key)
    except Exception as e:
        logger.warning(f"Stripe webhook verification failed: {str(e)}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid webhook")

    event_type = event["type"]

    # Handle commission invoices being paid.
    if event_type in ("invoice.paid", "invoice.payment_succeeded"):
        invoice = event.get("data", {}).get("object", {})
        metadata = invoice.get("metadata") or {}
        if metadata.get("invoice_type") == "commission" and metadata.get("user_email"):
            user_email = metadata.get("user_email")
            invoice_id = invoice.get("id")
            db = await get_database()
            await db.users.update_one(
                {"email": user_email, "commission_invoice_id": invoice_id},
                {"$set": {
                    "commission_invoice_status": "paid",
                    "commission_due": 0.0,
                    "commission_blocked": False,
                }},
            )
        return {"status": "success"}


    if event_type == "checkout.session.completed":
        session = event["data"]["object"]
        user_email = (session.get("metadata") or {}).get("user_email")
        plan = (session.get("metadata") or {}).get("plan")
        is_trial = ((session.get("metadata") or {}).get("is_trial") == "true")
        subscription_id = session.get("subscription")
        customer_id = session.get("customer")

        if user_email and plan:
            db = await get_database()

            expires_at_iso: Optional[str] = None
            trial_start_iso: Optional[str] = None
            trial_end_iso: Optional[str] = None

            if subscription_id:
                try:
                    stripe_sub = stripe.Subscription.retrieve(subscription_id)
                    # current_period_end is the authoritative "paid-through" timestamp
                    cpe = stripe_sub.get("current_period_end")
                    if cpe:
                        expires_at_iso = datetime.fromtimestamp(int(cpe), tz=timezone.utc).isoformat()

                    # trial_* are timestamps (or None)
                    ts = stripe_sub.get("trial_start")
                    te = stripe_sub.get("trial_end")
                    if ts:
                        trial_start_iso = datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
                    if te:
                        trial_end_iso = datetime.fromtimestamp(int(te), tz=timezone.utc).isoformat()
                except Exception:
                    logger.exception("Failed to retrieve Stripe subscription during webhook handling")

            update_doc = {
                "subscription_plan": plan,
                "subscription_expires_at": expires_at_iso,
                "stripe_customer_id": customer_id,
                "stripe_subscription_id": subscription_id,
            }

            # Persist pricing_model so the trading engine can enforce commission logic.
            pricing_model = (session.get("metadata") or {}).get("pricing_model")
            if pricing_model in ("flat", "hybrid"):
                update_doc["pricing_model"] = pricing_model
                update_doc["commission_rate"] = COMMISSION_RATES.get(plan, 0.15) if pricing_model == "hybrid" else 0.0
            else:
                # Default legacy users to HYBRID when the tier implies commission.
                update_doc.setdefault("pricing_model", "hybrid")
                update_doc.setdefault("commission_rate", COMMISSION_RATES.get(plan, 0.15))


            # If this checkout created a trial subscription, store trial metadata and lock trial usage.
            if is_trial:
                update_doc.update({
                    "trial_used": True,
                    "trial_used_at": datetime.now(timezone.utc).isoformat(),
                    "trial_started_at": trial_start_iso,
                    "trial_ends_at": trial_end_iso,
                })

            await db.users.update_one({"email": user_email}, {"$set": update_doc})
            logger.info(f"Updated subscription for {user_email} to {plan} (trial={is_trial})")

    return {"status": "success"}

def _send_email_smtp(to_email: str, subject: str, body: str) -> bool:
    smtp_host = os.environ.get("SMTP_HOST")
    smtp_user = os.environ.get("SMTP_USER")
    smtp_pass = os.environ.get("SMTP_PASS")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    from_email = os.environ.get("FROM_EMAIL", smtp_user or "no-reply@example.com")

    if not smtp_host or not smtp_user or not smtp_pass:
        logger.warning("SMTP is not configured; trial reminder email not sent")
        return False

    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = from_email
    msg["To"] = to_email

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.starttls()
        server.login(smtp_user, smtp_pass)
        server.send_message(msg)

    return True

@router.post("/send-trial-expiry-reminders")
async def send_trial_expiry_reminders():
    """
    Call this endpoint from a cron job (e.g., every hour).
    It emails users whose trial ends within the next 24 hours and who haven't been notified yet.
    """
    db = await get_database()
    now = datetime.now(timezone.utc)

    # We store trial_ends_at as ISO string (from webhook). Query in Mongo as string comparisons is unsafe;
    # so we parse in application code for correctness.
    cursor = db.users.find({"trial_used": True, "trial_ends_at": {"$ne": None}, "trial_expiry_notified": {"$ne": True}})
    notified = 0
    checked = 0

    async for u in cursor:
        checked += 1
        te = u.get("trial_ends_at")
        try:
            trial_end = datetime.fromisoformat(te.replace("Z", "+00:00")) if isinstance(te, str) else None
        except Exception:
            trial_end = None

        if not trial_end:
            continue

        delta = trial_end - now
        if delta.total_seconds() <= 0:
            continue
        if delta.total_seconds() > 24 * 3600:
            continue

        email = u.get("email")
        if not email:
            continue

        subject = "Your Crybo Trader trial is ending soon"
        body = (
            f"Hello,\n\n"
            f"Your free trial ends on {trial_end.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}.\n"
            f"If you do not want to be charged, please cancel your subscription before the trial ends.\n\n"
            f"Regards,\nCrybo Trader"
        )

        try:
            if _send_email_smtp(email, subject, body):
                await db.users.update_one({"email": email}, {"$set": {"trial_expiry_notified": True, "trial_expiry_notified_at": now.isoformat()}})
                notified += 1
        except Exception:
            logger.exception("Failed sending trial reminder email")

    return {"checked": checked, "notified": notified}
