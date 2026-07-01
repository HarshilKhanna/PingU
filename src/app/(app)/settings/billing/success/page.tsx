"use client";

import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { CheckCircle2, Loader2 } from "lucide-react";
import { useSearchParams, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useBillingStatus } from "@/hooks/useApi";

function BillingSuccessContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const plan = searchParams.get("plan");
  const { mutate } = useBillingStatus();
  const [activating, setActivating] = useState(true);

  useEffect(() => {
    async function activate() {
      if (!plan) return;
      try {
        await api.post("/billing/activate", { plan });
        await mutate(); // Refresh the cached plan status
      } catch (err) {
        console.error("Failed to activate plan after payment", err);
      } finally {
        setActivating(false);
      }
    }
    activate();
  }, [plan, mutate]);

  return (
    <div className="flex-1 flex items-center justify-center p-4">
      <Card className="max-w-md w-full border-border bg-card shadow-lg">
        <CardHeader className="text-center pt-8 pb-2">
          <div className="mx-auto w-16 h-16 bg-green-500/10 rounded-full flex items-center justify-center mb-4">
            <CheckCircle2 className="w-10 h-10 text-green-500" />
          </div>
          <CardTitle className="text-2xl font-bold text-foreground">Payment Successful!</CardTitle>
          <CardDescription className="text-base mt-2">
            Your workspace has been successfully upgraded.
          </CardDescription>
        </CardHeader>
        <CardContent className="text-center text-sm text-muted-foreground pb-8">
          {activating ? (
            <div className="flex items-center justify-center gap-2 mt-4 text-primary">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Activating your {plan} plan...</span>
            </div>
          ) : (
            <p className="mt-4">
              Thank you for upgrading to the <strong className="text-foreground capitalize">{plan}</strong> plan. You now have access to all the features included in this tier.
            </p>
          )}
        </CardContent>
        <CardFooter className="flex justify-center pb-8">
          <Button 
            className="rounded-full font-semibold px-8" 
            disabled={activating}
            onClick={() => router.push("/settings/billing")}
          >
            Return to Billing
          </Button>
        </CardFooter>
      </Card>
    </div>
  );
}

export default function BillingSuccessPage() {
  return (
    <Suspense fallback={
      <div className="flex-1 flex items-center justify-center p-4">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
      </div>
    }>
      <BillingSuccessContent />
    </Suspense>
  );
}
