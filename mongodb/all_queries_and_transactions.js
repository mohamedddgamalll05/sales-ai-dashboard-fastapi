// ============================================
// ALL MONGODB QUERIES AND TRANSACTIONS
// Complete reference for project deliverables
// ============================================

use sales_db;

// ============================================
// CRUD OPERATIONS
// ============================================

// --- CREATE (Insert) Operations ---

// 1. Insert a new user (Signup)
db.users.insertOne({
  name: "John Doe",
  email: "john.doe@example.com",
  password_hash: "hashed_password_here",
  created_at: new Date()
});

// 2. Insert a prediction
db.predictions.insertOne({
  user_id: "USER_ID_HERE",
  input_data: {
    quantity: 100,
    sales_price: 50.0
  },
  prediction: 1,
  model_version: "1.0",
  created_at: new Date()
});

// 3. Insert multiple dataset records
db.dataset.insertMany([
  {
    invoice_type: "Sales",
    date: new Date(),
    item: "Product A",
    quantity: 10,
    sales_price: 25.0,
    amount: 250.0,
    balance: 0
  },
  {
    invoice_type: "Sales",
    date: new Date(),
    item: "Product B",
    quantity: 5,
    sales_price: 50.0,
    amount: 250.0,
    balance: 0
  }
]);

// 4. Insert ML model
db.models.insertOne({
  model_name: "sales_classifier",
  version: "1.0",
  model_binary: BinData(0, "BASE64_ENCODED_MODEL_HERE"),
  trained_at: new Date()
});

// --- READ Operations ---

// 1. Read all users
db.users.find();

// 2. Read user by email (for login)
db.users.find({ email: "john.doe@example.com" });

// 3. Read user by ID
db.users.findOne({ _id: ObjectId("USER_ID_HERE") });

// 4. Read dataset with limit (for dashboard)
db.dataset.find().limit(5);

// 5. Read all predictions
db.predictions.find();

// 6. Read predictions by user_id
db.predictions.find({ user_id: "USER_ID_HERE" });

// 7. Read predictions sorted by date
db.predictions.find().sort({ created_at: -1 }).limit(10);

// 8. Read dataset with filters
db.dataset.find({ amount: { $gt: 1000 } });

// 9. Read dataset grouped by item
db.dataset.find({ item: "Product A" });

// 10. Find users created in the last 7 days
db.users.find({
  created_at: { $gte: new Date(Date.now() - 7 * 24 * 60 * 60 * 1000) }
});

// 11. Find high-value invoices
db.dataset.find({ amount: { $gt: 1000 } }).sort({ amount: -1 });

// --- UPDATE Operations (Optional) ---

// 1. Update user password
db.users.updateOne(
  { email: "john.doe@example.com" },
  { $set: { password_hash: "new_hashed_password" } }
);

// 2. Update user name
db.users.updateOne(
  { email: "john.doe@example.com" },
  { $set: { name: "John Updated" } }
);

// --- DELETE Operations ---

// 1. Delete a user (used in delete account - see transactions for atomic version)
db.users.deleteOne({ email: "john.doe@example.com" });

// 2. Delete predictions by user_id
db.predictions.deleteMany({ user_id: "USER_ID_HERE" });

// 3. Delete a specific prediction
db.predictions.deleteOne({ _id: ObjectId("PREDICTION_ID_HERE") });

// ============================================
// INDEXES
// ============================================

// Create indexes
db.users.createIndex({ email: 1 }, { name: "email_index" });
db.predictions.createIndex({ user_id: 1 }, { name: "user_id_index" });
db.predictions.createIndex({ created_at: -1 }, { name: "created_at_index" });
db.dataset.createIndex({ amount: -1 }, { name: "amount_index" });
db.dataset.createIndex({ item: 1 }, { name: "item_index" });
db.dataset.createIndex({ invoice_type: 1 }, { name: "invoice_type_index" });

// List all indexes
db.users.getIndexes();
db.predictions.getIndexes();
db.dataset.getIndexes();

// Explain queries to show performance
db.users.find({ email: "test@test.com" }).explain("executionStats");
db.predictions.find({ user_id: "some_user_id" }).explain("executionStats");
db.dataset.find({ amount: { $gt: 1000 } }).sort({ amount: -1 }).limit(10).explain("executionStats");

// ============================================
// AGGREGATION PIPELINES
// ============================================

// 1. Total Sales (Sum of all amounts)
db.dataset.aggregate([
  {
    $group: {
      _id: null,
      total_sales: { $sum: "$amount" },
      count: { $sum: 1 }
    }
  }
]);

// 2. Average Quantity
db.dataset.aggregate([
  {
    $group: {
      _id: null,
      average_quantity: { $avg: "$quantity" },
      min_quantity: { $min: "$quantity" },
      max_quantity: { $max: "$quantity" }
    }
  }
]);

// 3. Median Amount (approximate)
db.dataset.aggregate([
  { $sort: { amount: 1 } },
  {
    $group: {
      _id: null,
      amounts: { $push: "$amount" },
      count: { $sum: 1 }
    }
  },
  {
    $project: {
      median_index: { $floor: { $divide: ["$count", 2] } },
      amounts: 1,
      count: 1
    }
  }
]);

// 4. Top Items by Total Amount
db.dataset.aggregate([
  {
    $group: {
      _id: "$item",
      total_amount: { $sum: "$amount" },
      total_quantity: { $sum: "$quantity" },
      invoice_count: { $sum: 1 }
    }
  },
  { $sort: { total_amount: -1 } },
  { $limit: 10 }
]);

// 5. Category Frequencies (Invoice Types)
db.dataset.aggregate([
  {
    $group: {
      _id: "$invoice_type",
      count: { $sum: 1 },
      total_amount: { $sum: "$amount" }
    }
  },
  { $sort: { count: -1 } }
]);

// 6. Distribution Statistics
db.dataset.aggregate([
  {
    $group: {
      _id: null,
      count: { $sum: 1 },
      avg_amount: { $avg: "$amount" },
      min_amount: { $min: "$amount" },
      max_amount: { $max: "$amount" },
      avg_quantity: { $avg: "$quantity" },
      avg_sales_price: { $avg: "$sales_price" }
    }
  }
]);

// 7. Count predictions by model version
db.predictions.aggregate([
  {
    $group: {
      _id: "$model_version",
      count: { $sum: 1 }
    }
  }
]);

// 8. Find users with most predictions
db.predictions.aggregate([
  {
    $group: {
      _id: "$user_id",
      prediction_count: { $sum: 1 }
    }
  },
  { $sort: { prediction_count: -1 } },
  { $limit: 10 }
]);

// 9. Date-based Analysis
db.dataset.aggregate([
  {
    $group: {
      _id: { $dateToString: { format: "%Y-%m", date: "$date" } },
      total_sales: { $sum: "$amount" },
      invoice_count: { $sum: 1 }
    }
  },
  { $sort: { _id: 1 } }
]);

// ============================================
// TRANSACTIONS (ACID)
// ============================================

// TRANSACTION 1: Delete User and All Predictions (SUCCESS SCENARIO)
session = db.getMongo().startSession();
session.startTransaction();

try {
  const userId = ObjectId("USER_ID_HERE");
  const userIdStr = userId.toString();
  
  // Delete user
  const deleteUserResult = session.getDatabase("sales_db").users.deleteOne(
    { _id: userId },
    { session: session }
  );
  
  // Delete all predictions for this user
  const deletePredictionsResult = session.getDatabase("sales_db").predictions.deleteMany(
    { user_id: userIdStr },
    { session: session }
  );
  
  // If both operations succeed, commit the transaction
  session.commitTransaction();
  
  print("✅ Transaction committed successfully");
  print(`   Deleted user: ${deleteUserResult.deletedCount}`);
  print(`   Deleted predictions: ${deletePredictionsResult.deletedCount}`);
  
} catch (e) {
  // If any operation fails, rollback everything
  session.abortTransaction();
  print("❌ Transaction aborted due to error:");
  print(`   ${e.message}`);
}

session.endSession();

// TRANSACTION 2: Rollback Scenario
session = db.getMongo().startSession();
session.startTransaction();

try {
  const userId = ObjectId("USER_ID_HERE");
  const userIdStr = userId.toString();
  
  // Delete user
  session.getDatabase("sales_db").users.deleteOne(
    { _id: userId },
    { session: session }
  );
  
  // Intentionally cause an error (e.g., invalid operation)
  // This will trigger rollback
  session.getDatabase("sales_db").predictions.deleteMany(
    { user_id: userIdStr, invalidField: { $invalid: "operation" } }, // Invalid query
    { session: session }
  );
  
  session.commitTransaction();
  
} catch (e) {
  // Transaction will be rolled back automatically
  session.abortTransaction();
  print("✅ Transaction rolled back successfully (as expected)");
  print(`   Error: ${e.message}`);
}

session.endSession();

// TRANSACTION 3: Log Prediction AND Update Usage Stats (Alternative Example)
session = db.getMongo().startSession();
session.startTransaction();

try {
  const userId = ObjectId("USER_ID_HERE");
  const userIdStr = userId.toString();
  
  // Insert prediction
  session.getDatabase("sales_db").predictions.insertOne(
    {
      user_id: userIdStr,
      input_data: { quantity: 100, sales_price: 50.0 },
      prediction: 1,
      model_version: "1.0",
      created_at: new Date()
    },
    { session: session }
  );
  
  session.commitTransaction();
  print("✅ Prediction logged atomically");
  
} catch (e) {
  session.abortTransaction();
  print("❌ Transaction aborted - prediction not saved");
  print(`   ${e.message}`);
}

session.endSession();

