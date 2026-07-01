"use client";

import { Breadcrumb, BreadcrumbItem, BreadcrumbList, BreadcrumbPage, BreadcrumbLink, BreadcrumbSeparator } from "@/components/ui/breadcrumb";
import { Card, CardContent, CardHeader, CardTitle, CardDescription, CardFooter } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Check, Loader2 } from "lucide-react";
import { useBillingPlans, useBillingStatus } from "@/hooks/useApi";
import { api } from "@/lib/api";
import { useState } from "react";
import { toast } from "sonner";
import { Skeleton } from "@/components/ui/skeleton";

import Script from "next/script";

export default function BillingSettingsPage() {
  const { billing, isLoading: statusLoading, mutate } = useBillingStatus();
  const { plans, isLoading: plansLoading } = useBillingPlans();
  const [loadingPlan, setLoadingPlan] = useState<string | null>(null);

  const currentPlan = billing?.plan || "free";

  const handleSubscribe = async (planId: string) => {
    try {
      setLoadingPlan(planId);
      
      // If downgrading to free, just activate immediately
      if (planId === "free") {
        await api.post("/billing/activate", { plan: planId });
        await mutate();
        toast.success("Downgraded to Free plan successfully");
        return;
      }
      
      // 1. Create order on the server
      const res = await api.post("/billing/checkout", { plan: planId });
      
      // 2. Initialize Razorpay Checkout
      const options = {
        key: res.key_id,
        amount: res.amount,
        currency: res.currency,
        name: "PingU",
        description: `${res.plan_name} Plan Subscription`,
        order_id: res.order_id,
        handler: async function (response: any) {
          try {
            // 3. Verify signature on the server
            await api.post("/billing/verify", {
              razorpay_order_id: response.razorpay_order_id,
              razorpay_payment_id: response.razorpay_payment_id,
              razorpay_signature: response.razorpay_signature,
              plan: planId
            });
            await mutate();
            toast.success(`Successfully upgraded to ${res.plan_name} plan!`);
          } catch (err) {
            console.error("Signature verification failed", err);
            toast.error("Payment verification failed. Please contact support.");
          }
        },
        prefill: {
          email: res.customer_email,
        },
        theme: {
          color: "#0f172a" // PingU dark theme brand color (slate-900)
        },
        config: {
          display: {
            blocks: {
              upi: {
                name: "Pay with UPI / QR",
                instruments: [
                  { method: "upi" }
                ]
              },
              cards: {
                name: "Pay with Card",
                instruments: [
                  { method: "card" }
                ]
              },
              other: {
                name: "Other Methods",
                instruments: [
                  { method: "netbanking" },
                  { method: "wallet" }
                ]
              }
            },
            sequence: ["block.upi", "block.cards", "block.other"],
            preferences: {
              show_default_blocks: false
            }
          }
        }
      };

      // @ts-ignore
      const rzp = new window.Razorpay(options);
      rzp.on("payment.failed", function (response: any) {
        toast.error(`Payment failed: ${response.error.description}`);
      });
      rzp.open();

    } catch (error) {
      console.error("Failed to checkout", error);
      toast.error("Failed to initiate checkout");
    } finally {
      setLoadingPlan(null);
    }
  };

  return (
    <>
      <Script src="https://checkout.razorpay.com/v1/checkout.js" strategy="lazyOnload" />
      <div className="space-y-6 max-w-6xl mx-auto w-full pb-10">
        <div className="flex items-center justify-between">
          <Breadcrumb>
          <BreadcrumbList>
            <BreadcrumbItem>
              <BreadcrumbLink href="/dashboard" className="text-muted-foreground">Home</BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbLink href="/settings/profile" className="text-muted-foreground">Settings</BreadcrumbLink>
            </BreadcrumbItem>
            <BreadcrumbSeparator />
            <BreadcrumbItem>
              <BreadcrumbPage className="text-foreground">Billing</BreadcrumbPage>
            </BreadcrumbItem>
          </BreadcrumbList>
        </Breadcrumb>
      </div>

      <div>
        <h1 className="text-2xl font-bold tracking-tight">Billing & Plans</h1>
        <p className="text-muted-foreground text-sm mt-1">Manage your subscription to increase limits and enable advanced features.</p>
      </div>

      <div className="grid lg:grid-cols-3 gap-6 pt-4">
        {plansLoading ? (
          <>
            <Skeleton className="h-[400px] w-full rounded-xl" />
            <Skeleton className="h-[400px] w-full rounded-xl" />
            <Skeleton className="h-[400px] w-full rounded-xl" />
          </>
        ) : plans?.map((plan: any) => {
          const isActive = currentPlan === plan.id;
          const isDowngrade = 
             (currentPlan === "pro" && plan.id !== "pro") || 
             (currentPlan === "standard" && plan.id === "free");
             
          return (
            <Card 
              key={plan.id} 
              className={`relative flex flex-col ${isActive ? 'border-primary ring-1 ring-primary/20 bg-primary/5' : 'border-border bg-card'}`}
            >
              <CardHeader className="pt-6">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-lg">{plan.name}</CardTitle>
                  {plan.highlight && !isActive && (
                    <div className="px-3 py-1 bg-primary text-primary-foreground text-[11px] font-bold uppercase tracking-wider rounded-full">
                      Most Popular
                    </div>
                  )}
                  {isActive && (
                    <div className="px-3 py-1 bg-green-500 text-white text-[11px] font-bold uppercase tracking-wider rounded-full">
                      Current Plan
                    </div>
                  )}
                </div>
                <CardDescription>
                  <span className="text-3xl font-bold text-foreground">₹{plan.price_inr}</span>
                  <span className="text-muted-foreground"> / month</span>
                </CardDescription>
              </CardHeader>
              
              <CardContent className="flex-1">
                <ul className="space-y-3 text-sm text-muted-foreground">
                  {plan.features.map((feature: string, idx: number) => (
                    <li key={idx} className="flex items-start gap-2">
                      <Check className="h-4 w-4 text-primary shrink-0 mt-0.5" />
                      <span>{feature}</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
              
              <CardFooter>
                <Button 
                  className="w-full font-semibold rounded-full" 
                  variant={isActive ? "outline" : (plan.highlight ? "default" : "secondary")}
                  disabled={isActive || loadingPlan === plan.id || statusLoading}
                  onClick={() => handleSubscribe(plan.id)}
                >
                  {loadingPlan === plan.id && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                  {isActive ? "Active" : isDowngrade ? "Downgrade" : "Upgrade"}
                </Button>
              </CardFooter>
            </Card>
          );
        })}
      </div>
    </div>
    </>
  );
}
