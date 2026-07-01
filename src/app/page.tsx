"use client";

import { motion, Variants } from "framer-motion";
import Link from "next/link";
import { buttonVariants } from "@/components/ui/button";
import { Activity, ArrowRight, Shield, Zap, Globe, BarChart, Bell, History } from "lucide-react";

export default function LandingPage() {
  const container: Variants = {
    hidden: { opacity: 0 },
    show: {
      opacity: 1,
      transition: {
        staggerChildren: 0.1,
      },
    },
  };

  const item: Variants = {
    hidden: { opacity: 0, y: 20 },
    show: { opacity: 1, y: 0, transition: { duration: 0.5 } },
  };

  return (
    <div className="min-h-screen bg-[#000000] text-foreground flex flex-col selection:bg-white/10">
      {/* Header */}
      <header className="px-6 h-16 flex items-center justify-between sticky top-0 z-50">
        <div className="flex items-center gap-2">
          <span className="font-bold text-xl tracking-tight">PingU</span>
          <Activity className="w-5 h-5 text-foreground" />
        </div>
        <nav className="hidden md:flex gap-8 text-sm font-medium text-muted-foreground">
          <Link href="#product" className="hover:text-foreground transition-colors">Product</Link>
          <Link href="#features" className="hover:text-foreground transition-colors">Features</Link>
          <Link href="#pricing" className="hover:text-foreground transition-colors">Pricing</Link>
          <Link href="#docs" className="hover:text-foreground transition-colors">Docs</Link>
          <Link href="#changelog" className="hover:text-foreground transition-colors">Changelog</Link>
        </nav>
        <div className="flex items-center gap-4">
          <Link href="/dashboard" className="text-sm font-semibold hover:text-foreground text-muted-foreground transition-colors">
            Log in
          </Link>
          <Link href="/dashboard" className={buttonVariants({ className: "rounded-full px-5 h-8 text-xs font-semibold bg-primary text-primary-foreground hover:bg-primary/90" })}>
            Get Started
          </Link>
        </div>
      </header>

      {/* Hero Section */}
      <main className="flex-1 flex flex-col items-center justify-center px-6 py-24 text-center">
        <motion.div
          variants={container}
          initial="hidden"
          animate="show"
          className="max-w-4xl mx-auto space-y-8"
        >
          <motion.div variants={item} className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-secondary/30 border border-border/50 text-[11px] font-medium tracking-wide uppercase">
            <span className="flex h-2 w-2 rounded-full bg-success"></span>
            Always On. Always Monitoring.
          </motion.div>
          
          <motion.h1 variants={item} className="text-5xl md:text-[80px] leading-[1.1] font-bold tracking-tighter">
            Uptime you can trust. <br className="hidden md:block" />
            Alerts you can act on.
          </motion.h1>
          
          <motion.p variants={item} className="text-base md:text-lg text-muted-foreground max-w-2xl mx-auto leading-relaxed">
            PingU monitors your websites, APIs, and services from <br className="hidden md:block" />
            multiple regions — so you know the moment something breaks.
          </motion.p>
          
          <motion.div variants={item} className="flex flex-col sm:flex-row items-center justify-center gap-4 pt-4">
            <Link href="/dashboard" className={buttonVariants({ size: "lg", className: "rounded-full px-8 h-12 text-sm font-semibold bg-primary text-primary-foreground hover:bg-primary/90" })}>
              Start Monitoring Free
            </Link>
            <Link href="#demo" className={buttonVariants({ variant: "outline", size: "lg", className: "rounded-full px-8 h-12 text-sm font-semibold border-border bg-transparent hover:bg-muted" })}>
              View Demo
            </Link>
          </motion.div>

          <motion.div variants={item} className="pt-20 pb-10">
            <p className="text-xs text-muted-foreground mb-8">Trusted by teams around the world</p>
            <div className="flex flex-wrap items-center justify-center gap-8 md:gap-12 text-muted-foreground opacity-50 grayscale">
              <div className="flex items-center gap-2 font-bold text-lg"><Activity className="w-5 h-5"/> digitalocean</div>
              <div className="flex items-center gap-2 font-bold text-lg"><span className="text-2xl">▲</span> Vercel</div>
              <div className="flex items-center gap-2 font-bold text-lg"><Globe className="w-5 h-5"/> CLOUDFLARE</div>
              <div className="flex items-center gap-2 font-bold text-lg"><Zap className="w-5 h-5"/> supabase</div>
              <div className="flex items-center gap-2 font-bold text-lg"><Globe className="w-5 h-5"/> planetscale</div>
            </div>
          </motion.div>
        </motion.div>

        {/* Feature Grid */}
        <motion.div 
          id="features"
          variants={container}
          initial="hidden"
          whileInView="show"
          viewport={{ once: true, margin: "-100px" }}
          className="grid md:grid-cols-4 gap-4 max-w-5xl mx-auto w-full mt-10"
        >
          {[
            { icon: Globe, title: "Global Monitoring", desc: "Checks from 35+ regions every 30s." },
            { icon: Bell, title: "Real-time Alerts", desc: "Instant notifications via email, webhook, & more." },
            { icon: BarChart, title: "Detailed Insights", desc: "Latency, uptime, and performance trends." },
            { icon: History, title: "Incident History", desc: "Full timeline and status history for every event." }
          ].map((feat, i) => (
            <motion.div key={i} variants={item} className="p-6 rounded-2xl border border-border bg-[#0a0a0a] text-left flex flex-col gap-4">
              <div className="w-10 h-10 rounded-lg flex items-center justify-center">
                <feat.icon className="w-5 h-5 text-muted-foreground" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-foreground mb-1">{feat.title}</h3>
                <p className="text-muted-foreground text-[13px] leading-relaxed pr-4">{feat.desc}</p>
              </div>
            </motion.div>
          ))}
        </motion.div>
      </main>

    </div>
  );
}
