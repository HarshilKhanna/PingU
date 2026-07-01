"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { auth } from "@/lib/auth";
import { Activity } from "lucide-react";

function AuthCallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [error, setError] = useState("");

  useEffect(() => {
    const code = searchParams.get("code");
    const errorParam = searchParams.get("error");

    if (errorParam) {
      setError(`Google Auth Error: ${errorParam}`);
      return;
    }

    if (!code) {
      setError("No authorization code found.");
      return;
    }

    // Exchange code for our JWT token
    auth.googleLogin(code)
      .then(() => {
        router.push("/dashboard");
      })
      .catch((err) => {
        setError(err.data?.detail || "Failed to authenticate with backend.");
      });
  }, [searchParams, router]);

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-muted/30 px-4">
        <div className="w-full max-w-md text-center space-y-4">
          <div className="p-4 rounded-md bg-destructive/10 text-destructive font-medium border border-destructive/20">
            {error}
          </div>
          <button 
            onClick={() => router.push("/login")}
            className="text-sm font-medium text-primary hover:underline"
          >
            Return to Login
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-muted/30 px-4">
      <div className="flex flex-col items-center justify-center text-center space-y-4">
        <div className="w-12 h-12 rounded-2xl bg-primary/10 flex items-center justify-center animate-pulse ring-1 ring-primary/20">
          <Activity className="w-6 h-6 text-primary" />
        </div>
        <h1 className="text-xl font-medium tracking-tight">Authenticating...</h1>
        <p className="text-sm text-muted-foreground">Please wait while we log you in.</p>
      </div>
    </div>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense fallback={
      <div className="min-h-screen flex items-center justify-center bg-muted/30 px-4">
        <Activity className="w-6 h-6 text-primary animate-pulse" />
      </div>
    }>
      <AuthCallbackContent />
    </Suspense>
  );
}
