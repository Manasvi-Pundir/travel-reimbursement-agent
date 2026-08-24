# Travel Reimbursement Approval Agent - Architecture Note

## 1. Problem Decomposition

The process is simple:

Claim submission, receipt extraction, policy check, validation, decision and approval.

First we collect the claim details and receipt. Then we check the policy and validate the claim before making a decision.

## 2. Chosen Pattern: Tool-Calling Agent with Rules

I would use a hybrid approach.

A pure LLM can misunderstand the policy and make an incorrect decision. A pure rules-based system may not handle unstructured receipts and unclear cases properly.

The LLM will call the required tools, while the actual business rules will be handled by Python code. This makes the system more reliable and easier to audit.

## 3. Components

* Claim API - receives claim details and receipts.
* Receipt Extractor - extracts amount, date and vendor from receipts.
* Policy Retriever - finds the relevant policy using keyword and vector search.
* T1-T5 Tools - handle policy, receipt, duplicate, decision and approval checks.
* LLM Orchestrator - calls the tools and returns structured JSON.
* Decision Store - stores decisions and audit details.
* Human Review - handles exceptions.

## 4. Workflow

1. Submit claim
2. Extract receipt details
3. Retrieve policy
4. Validate receipt
5. Check duplicate
6. Make decision
7. Check approval level
8. Approve, reject or send for manual review

## 5. Context and Reliability

* Every decision has a policy reference such as POL-1 or POL-5.
* Missing or unclear information goes to manual review.
* Low-confidence receipt extraction is not auto-approved.
* LLM output is checked using JSON schema.
* Tool inputs and outputs are stored for audit.

## 6. Enterprise Readiness

* Security - Role-based access for employees, managers and finance users.
* Privacy - Store receipts securely and mask unnecessary personal information.
* Integration - REST APIs can connect with existing finance systems.
* Monitoring - Track errors, response time, model usage and manual reviews.
* Cost - Use the LLM only when reasoning is required. Simple checks are handled by Python.

## 7. Deployment - GitHub

The code will be maintained in GitHub and deployed using GitHub Actions.

The deployment process is:

Developer → GitHub → GitHub Actions → Build and Test → Deploy Application

GitHub Actions will run tests and deploy changes after they are merged into the main branch.

API keys and other sensitive values will be stored in GitHub Secrets.

## 8. Risks and Next Steps

* Receipt fraud - Add receipt and anomaly checks.
* Prompt injection - Treat receipt text as untrusted input.
* Policy changes - Store the policy version with every decision.
* Threshold gaming - Monitor claims close to reimbursement limits.
* Model cost - Use the LLM only where required.

