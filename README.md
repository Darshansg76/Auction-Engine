# Online Auction Engine (Real-Time Bidding System)

## 1. Introduction

This project implements a secure real-time online auction system using low-level socket programming. The system follows a client-server architecture where multiple clients can connect to a central server and participate in live bidding.

The application uses TCP sockets for communication and SSL/TLS for secure data transmission. The system is designed to handle multiple concurrent users and provide real-time updates for auction activities.

---

## 2. Objectives

The main objectives of this project are:

* To understand and implement socket programming using TCP
* To design a multi-client client-server system
* To implement secure communication using SSL/TLS
* To support real-time bidding with multiple users
* To evaluate system performance under load

---

## 3. System Architecture

The system follows a client-server model:

* The server manages auction items, client connections, and bidding logic
* Multiple clients connect to the server over TCP
* All communication is encrypted using SSL/TLS
* Data is exchanged using a JSON-based protocol

Each client runs in parallel and communicates with the server independently.

---

## 4. Features

### Deliverable 1

* Multi-client support using sockets
* Real-time bidding system
* Live auction updates
* Chat functionality between users
* Secure communication using SSL/TLS

### Deliverable 2 (Enhancements)

* Improved concurrency using ThreadPoolExecutor
* Performance metrics tracking (bids, connections, failures)
* Load testing for scalability analysis
* Input validation (invalid bids, duplicate users)
* Graceful shutdown handling
* Better error handling and stability improvements

---

## 5. Project Structure

```
auction-engine/
│
├── server.py              # Auction server
├── client.py              # Client application
├── load_test.py           # Performance testing script
├── generate_certs.py      # SSL certificate generator
├── auction_items.xlsx     # Auction data source
├── server.crt             # SSL certificate
├── server.key             # Private key
└── README.md
```

---

## 6. Technologies Used

* Python
* TCP Socket Programming
* SSL/TLS (secure communication)
* Multithreading
* JSON for data exchange

---

## 7. Setup and Execution

### Step 1: Install Dependencies

```
pip install openpyxl
```

### Step 2: Generate SSL Certificates

```
python generate_certs.py
```

### Step 3: Start the Server

```
python server.py
```

### Step 4: Start the Client

```
python client.py
```

---

## 8. Client Commands

* bid <item_id> <amount> : Place a bid on an item
* items : View available auction items
* chat <message> : Send message to other users
* help : Display available commands
* quit : Exit the application

---

## 9. Performance Evaluation

Performance testing is implemented using the load_test.py script.

The following metrics are evaluated:

* SSL connection time (handshake latency)
* Bid round-trip time (RTT)
* Throughput (bids per second)
* Scalability with multiple clients (1, 5, 10, 20)
* Handling of failures and edge cases

To run the test:

```
python load_test.py
```

---

## 10. Error Handling and Improvements

The system includes:

* Validation for invalid or negative bids
* Handling of duplicate usernames
* Timeout for inactive clients
* Handling of abrupt client disconnections
* Protection against malformed or oversized messages
* SSL handshake failure handling

---

## 11. Conclusion

This project demonstrates the implementation of a secure and scalable network application using socket programming. It successfully integrates concurrency, real-time communication, and SSL-based security. The system also includes performance evaluation and optimization, fulfilling the requirements of the project.

---

## 12. Team Members

Name              -    SRN
Darshan S Govekar -    PES1UG24AM355
Dhanush S         -    PES1UG24AM360
Tarun Jaganathan  -    PES1UG24AM304

---

## 13. Repository Link

https://github.com/Darshansg76/Auction-Engine

---

## Note

This project uses self-signed SSL certificates for development purposes only.

